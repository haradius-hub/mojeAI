"""Runtime tests for the chat API and persistent conversation history."""
import io
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

# The chat route only needs the memory interface in these API tests. Avoid
# opening the user's real long-term memory database during test collection.
memory_stub = types.ModuleType("core.memory")
memory_stub.memory_manager = Mock()
sys.modules.setdefault("core.memory", memory_stub)

# DuckDuckGo is not used by these tests; keep the route import independent
# from an optional search package in minimal test environments.
ddgs_stub = types.ModuleType("ddgs")


class _UnusedDDGS:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


ddgs_stub.DDGS = _UnusedDDGS
sys.modules.setdefault("ddgs", ddgs_stub)

from flask import Flask
from core.database import DatabaseManager
from routes.chat import chat_bp
from routes import chat as chat_route


class ChatApiHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "mojeai.db")
        DatabaseManager(self.db_path).initialize()
        self.original_db_path = chat_route.conversation_manager.db_path
        self.original_data_dir = chat_route.Config.DATA_DIR
        chat_route.conversation_manager.db_path = self.db_path
        chat_route.Config.DATA_DIR = self.temp_dir.name

        self.app = Flask(__name__)
        self.app.register_blueprint(chat_bp)
        self.client = self.app.test_client()

        self.config_patch = patch.object(
            chat_route.Config, "nacti",
            return_value={
                "internet": False,
                "max_vzpominek": 5,
                "system_prompt": "Testovací systémový prompt",
            },
        )
        self.config_patch.start()
        self.memory_search_patch = patch.object(
            chat_route.memory_manager, "hledej", return_value=[]
        )
        self.memory_search_patch.start()
        self.memory_save_patch = patch.object(
            chat_route.memory_manager, "uloz"
        )
        self.memory_save_patch.start()

    def tearDown(self):
        self.memory_save_patch.stop()
        self.memory_search_patch.stop()
        self.config_patch.stop()
        chat_route.conversation_manager.db_path = self.original_db_path
        chat_route.Config.DATA_DIR = self.original_data_dir
        self.temp_dir.cleanup()

    def test_cancel_endpoint_terminates_registered_provider_process(self):
        request_id = "active-process-cancel-test"
        fake_process = Mock()
        fake_process.pid = 1234
        fake_process.is_alive.return_value = True
        chat_route._provider_processes[request_id] = fake_process
        try:
            response = self.client.post(
                "/api/chat/cancel", json={"request_id": request_id}
            )
            self.assertEqual(response.status_code, 202)
            fake_process.terminate.assert_called_once_with()
            self.assertIn(request_id, chat_route._cancelled_provider_requests)
        finally:
            chat_route._provider_processes.pop(request_id, None)
            chat_route._cancelled_provider_requests.discard(request_id)

    def test_cancel_requested_before_worker_starts_marks_message_interrupted(self):
        request_id = "cancel-before-start-test"
        cancel = self.client.post("/api/chat/cancel", json={"request_id": request_id})
        self.assertEqual(cancel.status_code, 202)
        with patch.object(chat_route.Providers, "generuj") as generate:
            response = self.client.post("/api/chat", json={
                "dotaz": "Přerušit ještě před startem",
                "model": "gemini",
                "request_id": request_id,
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "interrupted")
        generate.assert_not_called()

    def test_retry_reuses_original_user_message_without_duplicate(self):
        with patch.object(chat_route.Providers, "generuj",
                          side_effect=["❌ Chyba Gemini: service unavailable", "Odpověď po opakování"]):
            first = self.client.post("/api/chat", json={"dotaz": "Původní dotaz", "model": "gemini"})
            data = first.get_json()
            retry_response = self.client.post(
                "/api/conversations/" + data["conversation_id"] +
                "/messages/" + data["user_message_id"] + "/retry"
            )
        self.assertEqual(retry_response.status_code, 200)
        self.assertEqual(retry_response.get_json()["status"], "completed")
        loaded = chat_route.conversation_manager.get_conversation(data["conversation_id"])
        self.assertEqual([m["role"] for m in loaded["messages"]], ["user", "assistant", "assistant"])

    def test_branch_request_uses_only_selected_ancestor_history(self):
        with patch.object(chat_route.Providers, "generuj", return_value="Odpověď") as generate:
            first = self.client.post("/api/chat", json={"dotaz": "Původní otázka", "model": "gemini"})
            cid = first.get_json()["conversation_id"]
            branch = self.client.post("/api/chat", json={
                "dotaz": "Upravená otázka", "model": "gemini", "conversation_id": cid,
                "branch_mode": True, "parent_message_id": None
            })
        self.assertEqual(branch.status_code, 200)
        prompt = generate.call_args.args[0]
        self.assertIn("OTAZKA: Upravená otázka", prompt)
        self.assertNotIn("Původní otázka", prompt)

    def test_first_and_followup_requests_are_saved_as_one_message_chain(self):
        with patch.object(
            chat_route.Providers, "generuj",
            side_effect=["První odpověď", "Druhá odpověď"],
        ):
            first_response = self.client.post(
                "/api/chat",
                json={"dotaz": "První otázka", "model": "gemini"},
            )
            self.assertEqual(first_response.status_code, 200)
            first_data = first_response.get_json()
            conversation_id = first_data["conversation_id"]

            second_response = self.client.post(
                "/api/chat",
                json={
                    "dotaz": "Navazující otázka",
                    "model": "gemini",
                    "conversation_id": conversation_id,
                },
            )
            self.assertEqual(second_response.status_code, 200)
            second_data = second_response.get_json()

        self.assertEqual(second_data["conversation_id"], conversation_id)
        conversation = chat_route.conversation_manager.get_conversation(
            conversation_id
        )
        messages = conversation["messages"]
        self.assertEqual(
            [message["role"] for message in messages],
            ["user", "assistant", "user", "assistant"],
        )
        self.assertEqual(messages[0]["content"], "První otázka")
        self.assertEqual(messages[1]["content"], "První odpověď")
        self.assertEqual(messages[2]["parent_message_id"], messages[1]["id"])
        self.assertEqual(messages[3]["parent_message_id"], messages[2]["id"])
        self.assertEqual(messages[3]["status"], "completed")

    def test_model_exception_keeps_user_message_and_records_failed_reply(self):
        with patch.object(
            chat_route.Providers, "generuj",
            side_effect=RuntimeError("model unavailable"),
        ):
            response = self.client.post(
                "/api/chat",
                json={"dotaz": "Dotaz, který se nesmí ztratit", "model": "gemini"},
            )

        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        conversation = chat_route.conversation_manager.get_conversation(
            data["conversation_id"]
        )
        self.assertEqual(len(conversation["messages"]), 2)
        self.assertEqual(
            conversation["messages"][0]["content"],
            "Dotaz, který se nesmí ztratit",
        )
        failed_reply = conversation["messages"][1]
        self.assertEqual(failed_reply["role"], "assistant")
        self.assertEqual(failed_reply["status"], "failed")
        self.assertEqual(failed_reply["error_code"], "RuntimeError")

    def test_unknown_conversation_is_rejected_before_model_call(self):
        with patch.object(chat_route.Providers, "generuj") as generate:
            response = self.client.post(
                "/api/chat",
                json={
                    "dotaz": "Test",
                    "model": "gemini",
                    "conversation_id": "missing-conversation",
                },
            )

        self.assertEqual(response.status_code, 400)
        generate.assert_not_called()


    def test_html_attachment_is_read_as_source_text_not_executed(self):
        html_source = (
            "<!doctype html><html><head><title>Kalkulačka</title></head>"
            "<body><input id='hmotnost'><script>"
            "function prepocet(g){ return g * 0.015; }"
            "</script></body></html>"
        )
        with patch.object(
            chat_route.Providers, "generuj", return_value="Soubor obsahuje kalkulačku."
        ) as generate:
            response = self.client.post(
                "/api/chat",
                data={
                    "dotaz": "Vysvětli tuto kalkulačku",
                    "model": "gemini",
                    "file": (io.BytesIO(html_source.encode("utf-8")), "kalkulacka.htm"),
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        prompt = generate.call_args.args[0]
        self.assertIn("OBSAH NAHRANÉHO SOUBORU", prompt)
        self.assertIn("function prepocet(g)", prompt)
        self.assertIn("Kalkulačka", prompt)


    def test_followup_prompt_contains_previous_user_and_assistant_messages(self):
        with patch.object(
            chat_route.Providers, "generuj",
            side_effect=["Pamatuji si soubor.", "Navazuji na předchozí odpověď."],
        ) as generate:
            first = self.client.post(
                "/api/chat", json={"dotaz": "Řešíme výrobu mýdla.", "model": "gemini"}
            )
            conversation_id = first.get_json()["conversation_id"]
            second = self.client.post(
                "/api/chat",
                json={
                    "dotaz": "Jaké množství oleje jsme řešili?",
                    "model": "gemini",
                    "conversation_id": conversation_id,
                },
            )
        self.assertEqual(second.status_code, 200)
        second_prompt = generate.call_args_list[1].args[0]
        self.assertIn("Řešíme výrobu mýdla.", second_prompt)
        self.assertIn("Pamatuji si soubor.", second_prompt)
        self.assertIn("PŘEDCHOZÍ PRŮBĚH KONVERZACE", second_prompt)

    def test_editing_a_message_copies_all_original_attachments_and_keeps_old_answer(self):
        with patch.object(
            chat_route.Providers, "generuj",
            side_effect=["Původní odpověď", "Odpověď na opravený dotaz"],
        ) as generate:
            first = self.client.post(
                "/api/chat",
                data={
                    "dotaz": "Původní dotaz",
                    "model": "gemini",
                    "files": [
                        (io.BytesIO(b"Prvni obsah"), "prvni.txt"),
                        (io.BytesIO(b"Druhy obsah"), "druhy.md"),
                    ],
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(first.status_code, 200)
            first_data = first.get_json()
            edited = self.client.post(
                "/api/chat",
                json={
                    "dotaz": "Opravený dotaz",
                    "model": "gemini",
                    "conversation_id": first_data["conversation_id"],
                    "branch_mode": True,
                    "parent_message_id": None,
                    "source_message_id": first_data["user_message_id"],
                },
            )

        self.assertEqual(edited.status_code, 200, edited.get_json())
        edited_prompt = generate.call_args_list[1].args[0]
        self.assertIn("Prvni obsah", edited_prompt)
        self.assertIn("Druhy obsah", edited_prompt)
        conversation = chat_route.conversation_manager.get_conversation(
            first_data["conversation_id"]
        )
        self.assertEqual(
            [message["content"] for message in conversation["messages"]],
            ["Původní dotaz", "Původní odpověď", "Opravený dotaz", "Odpověď na opravený dotaz"],
        )
        copied_attachments = conversation["messages"][2]["attachments"]
        original_attachments = conversation["messages"][0]["attachments"]
        self.assertEqual(len(copied_attachments), 2)
        self.assertEqual(
            {item["original_name"] for item in copied_attachments},
            {"prvni.txt", "druhy.md"},
        )
        self.assertTrue(
            {item["storage_path"] for item in copied_attachments}.isdisjoint(
                {item["storage_path"] for item in original_attachments}
            )
        )
        for attachment in original_attachments + copied_attachments:
            stored_path = os.path.join(
                chat_route.Config.DATA_DIR, attachment["storage_path"]
            )
            self.assertTrue(os.path.isfile(stored_path))

    def test_new_branch_from_assistant_message_includes_selected_answer_as_context(self):
        with patch.object(
            chat_route.Providers, "generuj",
            side_effect=["Původní odpověď", "Alternativní pokračování"],
        ) as generate:
            first = self.client.post(
                "/api/chat", json={"dotaz": "Původní otázka", "model": "gemini"}
            )
            first_data = first.get_json()
            branch = self.client.post(
                "/api/chat",
                json={
                    "dotaz": "Jiný směr pokračování",
                    "model": "gemini",
                    "conversation_id": first_data["conversation_id"],
                    "branch_mode": True,
                    "parent_message_id": first_data["assistant_message_id"],
                },
            )

        self.assertEqual(branch.status_code, 200)
        branch_prompt = generate.call_args_list[1].args[0]
        self.assertIn("Původní otázka", branch_prompt)
        self.assertIn("Původní odpověď", branch_prompt)
        self.assertIn("Jiný směr pokračování", branch_prompt)

    def test_multiple_uploaded_files_are_parsed_saved_and_linked_to_one_message(self):
        with patch.object(
            chat_route.Providers, "generuj", return_value="Zpracoval jsem oba soubory."
        ) as generate:
            response = self.client.post(
                "/api/chat",
                data={
                    "dotaz": "Porovnej oba soubory",
                    "model": "gemini",
                    "files": [
                        (io.BytesIO(b"Obsah prvniho souboru"), "prvni.txt"),
                        (io.BytesIO(b"Obsah druheho souboru"), "druhy.md"),
                    ],
                },
                content_type="multipart/form-data",
            )

        self.assertEqual(response.status_code, 200)
        prompt = generate.call_args.args[0]
        self.assertIn("Obsah prvniho souboru", prompt)
        self.assertIn("Obsah druheho souboru", prompt)
        conversation = chat_route.conversation_manager.get_conversation(
            response.get_json()["conversation_id"]
        )
        user_message = conversation["messages"][0]
        self.assertEqual(
            [item["original_name"] for item in user_message["attachments"]],
            ["prvni.txt", "druhy.md"],
        )
        for attachment in user_message["attachments"]:
            stored = os.path.join(
                chat_route.Config.DATA_DIR, attachment["storage_path"]
            )
            self.assertTrue(os.path.isfile(stored))

    def test_upload_rejects_more_than_ten_files(self):
        files = [
            (io.BytesIO(f"Soubor {index}".encode("utf-8")), f"soubor{index}.txt")
            for index in range(11)
        ]
        response = self.client.post(
            "/api/chat",
            data={"dotaz": "Příliš mnoho souborů", "model": "gemini", "files": files},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 413)

    def test_uploaded_file_is_persisted_and_linked_to_user_message(self):
        html_source = "<html><body><h1>Trvalý soubor</h1></body></html>"
        with patch.object(
            chat_route.Providers, "generuj",
            side_effect=["Soubor přečten.", "Soubor je stále dostupný."],
        ) as generate:
            response = self.client.post(
                "/api/chat",
                data={
                    "dotaz": "Zapamatuj si tento soubor",
                    "model": "gemini",
                    "file": (io.BytesIO(html_source.encode("utf-8")), "poznamky.html"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(response.status_code, 200)
            data = response.get_json()
            conversation = chat_route.conversation_manager.get_conversation(
                data["conversation_id"]
            )
            attachment = conversation["messages"][0]["attachments"][0]
            stored_path = os.path.join(
                chat_route.Config.DATA_DIR, attachment["storage_path"]
            )
            self.assertTrue(os.path.isfile(stored_path))
            with open(stored_path, "r", encoding="utf-8") as stored:
                self.assertIn("Trvalý soubor", stored.read())

            followup = self.client.post(
                "/api/chat",
                json={
                    "dotaz": "Co obsahoval dříve přiložený soubor?",
                    "model": "gemini",
                    "conversation_id": data["conversation_id"],
                },
            )
            self.assertEqual(followup.status_code, 200)
            followup_prompt = generate.call_args_list[1].args[0]
            self.assertIn("Dříve přiložený soubor", followup_prompt)
            self.assertIn("Trvalý soubor", followup_prompt)

    def test_conversation_list_pin_and_reorder_endpoints(self):
        with patch.object(
            chat_route.Providers, "generuj",
            side_effect=["Odpověď A", "Odpověď B", "Odpověď C"],
        ):
            ids = []
            for question in ["Chléb", "Parfémy", "Servery"]:
                response = self.client.post(
                    "/api/chat", json={"dotaz": question, "model": "gemini"}
                )
                ids.append(response.get_json()["conversation_id"])

        for conversation_id in ids:
            response = self.client.post(
                f"/api/conversations/{conversation_id}/pin",
                json={"pinned": True},
            )
            self.assertEqual(response.status_code, 200)

        self.client.post(
            "/api/conversations/pinned-order",
            json={"conversation_ids": [ids[1], ids[2], ids[0]]},
        )
        listed = self.client.get("/api/conversations").get_json()["conversations"]
        self.assertEqual([item["id"] for item in listed[:3]], [ids[1], ids[2], ids[0]])
        self.assertEqual(self.client.get(
            f"/api/conversations/{ids[1]}"
        ).status_code, 200)


    def test_rename_conversation_endpoint(self):
        conversation = chat_route.conversation_manager.create_conversation("Původní")

        response = self.client.patch(
            "/api/conversations/" + conversation["id"],
            json={"title": "Nový název"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["title"], "Nový název")
        self.assertEqual(
            chat_route.conversation_manager.get_conversation(conversation["id"])["title"],
            "Nový název",
        )

    def test_rename_conversation_rejects_empty_title(self):
        conversation = chat_route.conversation_manager.create_conversation("Původní")
        response = self.client.patch(
            "/api/conversations/" + conversation["id"],
            json={"title": " "},
        )
        self.assertEqual(response.status_code, 400)

    def test_delete_conversation_endpoint_removes_uploads_and_keeps_other_chats(self):
        conversation = chat_route.conversation_manager.create_conversation("Smazat")
        other = chat_route.conversation_manager.create_conversation("Ponechat")
        message = chat_route.conversation_manager.add_message(
            conversation["id"], "user", "Příloha"
        )
        chat_route.conversation_manager.add_message(
            conversation["id"], "assistant", "Odpověď",
            parent_message_id=message["id"],
        )
        chat_route.conversation_manager.add_message(
            other["id"], "user", "Tento chat zůstane"
        )

        upload_dir = os.path.join(
            chat_route.Config.DATA_DIR, "uploads", conversation["id"]
        )
        os.makedirs(upload_dir)
        upload_path = os.path.join(upload_dir, "test.txt")
        with open(upload_path, "w", encoding="utf-8") as uploaded:
            uploaded.write("test")
        relative_path = os.path.relpath(
            upload_path, chat_route.Config.DATA_DIR
        ).replace("\\", "/")
        chat_route.conversation_manager.add_attachment(
            message["id"], "test.txt", relative_path, "text/plain",
            4, "a" * 64,
        )

        response = self.client.delete(
            "/api/conversations/" + conversation["id"]
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")
        self.assertFalse(os.path.exists(upload_path))
        self.assertFalse(os.path.exists(upload_dir))
        with self.assertRaises(chat_route.ConversationError):
            chat_route.conversation_manager.get_conversation(conversation["id"])
        self.assertEqual(
            chat_route.conversation_manager.get_conversation(other["id"])["messages"][0]["content"],
            "Tento chat zůstane",
        )

    def test_delete_unknown_conversation_returns_404(self):
        response = self.client.delete("/api/conversations/does-not-exist")
        self.assertEqual(response.status_code, 404)


    def test_retry_preserves_original_attachments_search_and_model_without_duplicate_user(self):
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[("První odpověď", False), ("Nová odpověď", False)],
        ) as run_request, patch.object(
            chat_route, "hledej_na_internetu", return_value="Výsledek vyhledávání"
        ) as search:
            first = self.client.post(
                "/api/chat",
                data={
                    "dotaz": "Najdi a vysvětli obsah souboru",
                    "model": "gemini",
                    "force_search": "true",
                    "file": (io.BytesIO(b"Obsah puvodni prilohy"), "poznamky.txt"),
                },
                content_type="multipart/form-data",
            )
            self.assertEqual(first.status_code, 200, first.get_json())
            first_data = first.get_json()
            retried = self.client.post(
                "/api/conversations/" + first_data["conversation_id"] +
                "/messages/" + first_data["user_message_id"] + "/retry",
                json={"request_id": "retry-preserve-data"},
            )

        self.assertEqual(retried.status_code, 200, retried.get_json())
        self.assertEqual(retried.get_json()["status"], "completed")
        retry_call = run_request.call_args_list[1]
        retry_prompt, retry_model, retry_request_id = retry_call.args
        self.assertEqual(retry_model, "gemini")
        self.assertEqual(retry_request_id, "retry-preserve-data")
        self.assertIn("Obsah puvodni prilohy", retry_prompt)
        self.assertIn("Výsledek vyhledávání", retry_prompt)
        self.assertEqual(search.call_count, 2)

        conversation = chat_route.conversation_manager.get_conversation(
            first_data["conversation_id"]
        )
        self.assertEqual(
            [message["role"] for message in conversation["messages"]],
            ["user", "assistant", "assistant"],
        )
        self.assertEqual(len(conversation["messages"][0]["attachments"]), 1)
        self.assertEqual(conversation["messages"][0]["content"], "Najdi a vysvětli obsah souboru")

    def test_retry_includes_the_original_parent_branch_context(self):
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[("Předchozí odpověď", False), ("Odpověď na pokračování", False),
                         ("Nově vygenerovaná odpověď", False)],
        ) as run_request:
            first = self.client.post(
                "/api/chat", json={"dotaz": "Předchozí otázka", "model": "gemini"}
            )
            cid = first.get_json()["conversation_id"]
            second = self.client.post(
                "/api/chat",
                json={"dotaz": "Navazující otázka", "model": "gemini", "conversation_id": cid},
            )
            second_data = second.get_json()
            retry = self.client.post(
                "/api/conversations/" + cid + "/messages/" +
                second_data["user_message_id"] + "/retry"
            )

        self.assertEqual(retry.status_code, 200, retry.get_json())
        prompt = run_request.call_args_list[2].args[0]
        self.assertIn("Předchozí otázka", prompt)
        self.assertIn("Předchozí odpověď", prompt)
        self.assertIn("Navazující otázka", prompt)
        self.assertEqual(run_request.call_args_list[2].args[1], "gemini")

    def test_retry_rejects_assistant_message_as_retry_target(self):
        with patch.object(chat_route, "_run_provider_request", return_value=("Odpověď", False)):
            first = self.client.post(
                "/api/chat", json={"dotaz": "Dotaz", "model": "gemini"}
            )
        data = first.get_json()
        response = self.client.post(
            "/api/conversations/" + data["conversation_id"] +
            "/messages/" + data["assistant_message_id"] + "/retry"
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("uživatelskou zprávu", response.get_json()["error"])

    def test_retry_records_provider_failure_and_can_be_retried_again(self):
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[
                ("Původní odpověď", False),
                RuntimeError("temporary provider failure"),
                ("Odpověď po další opravě", False),
            ],
        ) as run_request:
            first = self.client.post(
                "/api/chat", json={"dotaz": "Opakovatelný dotaz", "model": "gemini"}
            )
            data = first.get_json()
            failed_retry = self.client.post(
                "/api/conversations/" + data["conversation_id"] +
                "/messages/" + data["user_message_id"] + "/retry"
            )
            successful_retry = self.client.post(
                "/api/conversations/" + data["conversation_id"] +
                "/messages/" + data["user_message_id"] + "/retry"
            )

        self.assertEqual(failed_retry.status_code, 200)
        self.assertEqual(failed_retry.get_json()["status"], "failed")
        self.assertEqual(successful_retry.status_code, 200)
        self.assertEqual(successful_retry.get_json()["status"], "completed")
        conversation = chat_route.conversation_manager.get_conversation(data["conversation_id"])
        self.assertEqual(
            [message["role"] for message in conversation["messages"]],
            ["user", "assistant", "assistant", "assistant"],
        )
        self.assertEqual(conversation["messages"][-2]["status"], "failed")
        self.assertEqual(conversation["messages"][-1]["content"], "Odpověď po další opravě")
        self.assertEqual(run_request.call_count, 3)

    def test_retry_uses_configured_history_limits(self):
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[("Předchozí odpověď", False), ("Nová odpověď", False)],
        ) as run_request, patch.object(
            chat_route.Config, "nacti",
            return_value={
                "internet": False, "max_vzpominek": 5,
                "system_prompt": "Testovací systémový prompt",
                "max_history_messages": 2, "max_history_chars": 1800,
                "max_attachment_context_chars": 2500,
                "cloud_context_tokens": 8192, "response_reserve_tokens": 1024,
            },
        ):
            first = self.client.post(
                "/api/chat", json={"dotaz": "Historický dotaz", "model": "gemini"}
            )
            data = first.get_json()
            retry = self.client.post(
                "/api/conversations/" + data["conversation_id"] +
                "/messages/" + data["user_message_id"] + "/retry"
            )

        self.assertEqual(retry.status_code, 200, retry.get_json())
        prompt = run_request.call_args_list[1].args[0]
        self.assertIn("Historický dotaz", prompt)
        self.assertIn("PŘEDCHOZÍ PRŮBĚH KONVERZACE", prompt)


    def test_retry_repeats_automatic_web_search_triggered_by_settings(self):
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[("První odpověď", False), ("Opakovaná odpověď", False)],
        ) as run_request, patch.object(
            chat_route, "hledej_na_internetu", return_value="Aktuální výsledek"
        ) as search, patch.object(
            chat_route.Config, "nacti",
            return_value={
                "internet": True, "max_vzpominek": 5,
                "system_prompt": "Testovací systémový prompt",
            },
        ):
            first = self.client.post(
                "/api/chat", json={"dotaz": "Jaké jsou dnešní novinky?", "model": "gemini"}
            )
            data = first.get_json()
            retry = self.client.post(
                "/api/conversations/" + data["conversation_id"] +
                "/messages/" + data["user_message_id"] + "/retry"
            )

        self.assertEqual(first.status_code, 200, first.get_json())
        self.assertEqual(retry.status_code, 200, retry.get_json())
        self.assertEqual(search.call_count, 2)
        self.assertIn("Aktuální výsledek", run_request.call_args_list[1].args[0])


    def test_html_download_request_phrase_creates_artifact(self):
        html_source = "<!doctype html><html><body><h1>Hotový soubor</h1></body></html>"
        fence = chr(96) * 3
        model_answer = fence + "html filename=vystup.html\n" + html_source + "\n" + fence
        with patch.object(
            chat_route, "_run_provider_request", return_value=(model_answer, False)
        ):
            response = self.client.post(
                "/api/chat",
                json={"dotaz": "Můžeš to dát jako .html ke stažení?", "model": "gemini"},
            )
        self.assertEqual(response.status_code, 200, response.get_json())
        answer = response.get_json()["odpoved"]
        self.assertIn("vystup.html", answer)
        self.assertIn("/api/artifacts/", answer)
        self.assertNotIn("<!doctype html>", answer)
        conversation = chat_route.conversation_manager.get_conversation(
            response.get_json()["conversation_id"]
        )
        self.assertEqual(
            conversation["messages"][1]["attachments"][0]["original_name"],
            "vystup.html",
        )

    def test_explicit_html_file_request_returns_download_link_not_source_code(self):
        html_source = "<!doctype html><html lang=\"cs\"><head><meta charset=\"utf-8\"><title>Kalkulačka</title></head><body><h1>Kalkulačka</h1></body></html>"
        fence = chr(96) * 3
        model_answer = fence + "html filename=kalkulacka.html\n" + html_source + "\n" + fence
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[(model_answer, False), ("Mohu kalkulačku upravit.", False)],
        ) as run_request:
            response = self.client.post(
                "/api/chat",
                json={"dotaz": "Vytvoř mi HTML kalkulačku.", "model": "gemini"},
            )
            self.assertEqual(response.status_code, 200, response.get_json())
            answer = response.get_json()["odpoved"]
            self.assertIn("kalkulacka.html", answer)
            self.assertIn("/api/artifacts/", answer)
            self.assertNotIn("<!doctype html>", answer)
            conversation = chat_route.conversation_manager.get_conversation(
                response.get_json()["conversation_id"]
            )
            self.assertEqual(
                conversation["messages"][1]["attachments"][0]["original_name"],
                "kalkulacka.html",
            )
            followup = self.client.post(
                "/api/chat",
                json={
                    "dotaz": "Přidej do kalkulačky další výpočet.",
                    "model": "gemini",
                    "conversation_id": response.get_json()["conversation_id"],
                },
            )
        self.assertEqual(followup.status_code, 200, followup.get_json())
        followup_prompt = run_request.call_args_list[1].args[0]
        self.assertIn("<h1>Kalkulačka</h1>", followup_prompt)
        artifact_dir = os.path.join(chat_route.Config.DATA_DIR, "artifacts")
        files = [name for name in os.listdir(artifact_dir) if name.endswith(".html")]
        self.assertEqual(len(files), 1)
        with open(os.path.join(artifact_dir, files[0]), encoding="utf-8") as file:
            self.assertEqual(file.read(), html_source)

    def test_code_example_in_explanation_is_not_automatically_saved_as_artifact(self):
        fence = chr(96) * 3
        code_example = fence + "html\n<div>Ukázka</div>\n" + fence
        with patch.object(
            chat_route, "_run_provider_request", return_value=(code_example, False)
        ):
            response = self.client.post(
                "/api/chat",
                json={"dotaz": "Vysvětli mi tento HTML kód.", "model": "gemini"},
            )
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["odpoved"], code_example)
        artifact_dir = os.path.join(chat_route.Config.DATA_DIR, "artifacts")
        self.assertFalse(os.path.exists(artifact_dir))

    def test_retry_converts_requested_html_file_to_download_link(self):
        html_source = "<!doctype html><html><body>Nová kalkulačka</body></html>"
        fence = chr(96) * 3
        model_answer = fence + "html filename=nova-kalkulacka.html\n" + html_source + "\n" + fence
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[("Původní odpověď", False), (model_answer, False)],
        ):
            first = self.client.post(
                "/api/chat",
                json={"dotaz": "Vytvoř HTML kalkulačku.", "model": "gemini"},
            )
            data = first.get_json()
            retry = self.client.post(
                "/api/conversations/" + data["conversation_id"] +
                "/messages/" + data["user_message_id"] + "/retry"
            )
        self.assertEqual(retry.status_code, 200, retry.get_json())
        self.assertIn("nova-kalkulacka.html", retry.get_json()["odpoved"])
        self.assertNotIn("<!doctype html>", retry.get_json()["odpoved"])
        conversation = chat_route.conversation_manager.get_conversation(data["conversation_id"])
        self.assertEqual(
            conversation["messages"][-1]["attachments"][0]["original_name"],
            "nova-kalkulacka.html",
        )


    def test_generic_download_request_uses_html_for_interactive_calculator_context(self):
        html_source = "<!doctype html><html><body><button>Vypočítat</button></body></html>"
        metadata = "<!-- MOJEAI_ARTIFACT format=html filename=kalkulacka.html -->"
        fence = chr(96) * 3
        artifact_answer = metadata + "\\n" + fence + "html\\n" + html_source + "\\n" + fence
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[("Navrhli jsme interaktivní kalkulačku s formulářem.", False),
                         (artifact_answer, False)],
        ) as run_request:
            first = self.client.post("/api/chat", json={
                "dotaz": "Jak by mohla fungovat interaktivní kalkulačka?", "model": "gemini"
            })
            cid = first.get_json()["conversation_id"]
            second = self.client.post("/api/chat", json={
                "dotaz": "Můžeš to dát ke stažení?", "model": "gemini",
                "conversation_id": cid
            })
        self.assertEqual(second.status_code, 200, second.get_json())
        answer = second.get_json()["odpoved"]
        self.assertIn("kalkulacka.html", answer)
        self.assertNotIn("<!doctype html>", answer)
        self.assertIn("interaktivní kalkulačka", run_request.call_args_list[1].args[0])
        conversation = chat_route.conversation_manager.get_conversation(cid)
        self.assertEqual(
            conversation["messages"][-1]["attachments"][0]["original_name"],
            "kalkulacka.html",
        )

    def test_generic_download_request_supports_context_selected_markdown(self):
        markdown = "# Dokumentace projektu\\n\\n## Instalace\\nPostup instalace."
        metadata = "<!-- MOJEAI_ARTIFACT format=md filename=dokumentace.md -->"
        with patch.object(
            chat_route, "_run_provider_request",
            side_effect=[("Dokumentace má obsahovat instalaci a konfiguraci.", False),
                         (metadata + "\\n" + markdown, False)],
        ) as run_request:
            first = self.client.post("/api/chat", json={
                "dotaz": "Jak strukturovat dokumentaci projektu?", "model": "gemini"
            })
            cid = first.get_json()["conversation_id"]
            second = self.client.post("/api/chat", json={
                "dotaz": "Můžeš mi ji dát ke stažení?", "model": "gemini",
                "conversation_id": cid
            })
        self.assertEqual(second.status_code, 200, second.get_json())
        answer = second.get_json()["odpoved"]
        self.assertIn("dokumentace.md", answer)
        self.assertNotIn("# Dokumentace projektu", answer)
        conversation = chat_route.conversation_manager.get_conversation(cid)
        attachment = conversation["messages"][-1]["attachments"][0]
        self.assertEqual(attachment["original_name"], "dokumentace.md")
        with open(os.path.join(chat_route.Config.DATA_DIR, attachment["storage_path"]),
                  encoding="utf-8") as file:
            self.assertEqual(file.read(), markdown)
        self.assertIn("Markdown", run_request.call_args_list[1].args[0])

    def test_download_request_without_context_or_artifact_metadata_asks_instead_of_guessing(self):
        clarification = "Jaký typ souboru a k čemu ho potřebuješ?"
        with patch.object(
            chat_route, "_run_provider_request", return_value=(clarification, False)
        ):
            response = self.client.post("/api/chat", json={
                "dotaz": "Můžeš mi to dát ke stažení?", "model": "gemini"
            })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(response.get_json()["odpoved"], clarification)
        conversation = chat_route.conversation_manager.get_conversation(
            response.get_json()["conversation_id"]
        )
        self.assertEqual(conversation["messages"][1]["attachments"], [])


if __name__ == "__main__":
    unittest.main()
