# core/memory.py
import os
import sqlite3
import hashlib
import json
import math
from datetime import datetime
from config import Config

class MemoryManager:
    def __init__(self):
        # Slozky musi existovat jeste pred pripojenim SQLite.
        # MemoryManager se vytvari uz pri importu routes, tedy pred create_app().
        Config.init_dirs()

        self.db_path = os.path.join(Config.DATA_DIR, "pamet.db")
        self.model_path = None
        self.loaded_model_path = None
        self.llm = None
        self.embedding_error = None
        self.db = self._pripoj_db()
        
    def _pripoj_db(self):
        db = sqlite3.connect(self.db_path, check_same_thread=False)
        db.execute("""
            CREATE TABLE IF NOT EXISTS pamet (
                id TEXT PRIMARY KEY,
                text TEXT,
                zdroj TEXT,
                cas TEXT,
                embedding TEXT,
                embedding_model TEXT
            )
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(pamet)").fetchall()}
        if "embedding_model" not in columns:
            db.execute("ALTER TABLE pamet ADD COLUMN embedding_model TEXT")
        default_model = Config.nacti().get("embedding_model", "nomic-embed-text-v1.5.Q8_0.gguf")
        db.execute(
            "UPDATE pamet SET embedding_model = ? WHERE embedding_model IS NULL AND embedding IS NOT NULL",
            (default_model,),
        )
        db.commit()
        return db

    def _aktivni_model(self):
        model_id = Config.nacti().get("embedding_model", "nomic-embed-text-v1.5.Q8_0.gguf")
        dostupne = {item["id"]: item for item in Config.dostupne_embedding_modely()}
        model = dostupne.get(model_id)
        if not model:
            raise FileNotFoundError(
                f"Embeddingový model '{model_id}' není dostupný. Zkontroluj složku "
                f"{Config.EMBEDDINGS_DIR} a vyber model v Nastavení."
            )
        return model_id, model["cesta"]

    def zmen_model(self):
        self.llm = None
        self.loaded_model_path = None
        self.embedding_error = None

    @staticmethod
    def _embedding_storage_id(model_id):
        # Nové Qwen vektory mají odlišné nastavení poolingu než starší index.
        # Staré vektory proto zůstanou v databázi, ale nebudou se míchat s novými.
        if model_id.lower().startswith("qwen3-embedding-"):
            return f"{model_id}::qwen3-last-v1"
        return model_id

    def _ziskej_llm(self):
        model_id, model_path = self._aktivni_model()
        if self.embedding_error:
            raise RuntimeError(
                "Embeddingový model je dočasně vypnutý po předchozí chybě: "
                f"{self.embedding_error}. Znovu jej načti změnou modelu nebo restartem aplikace."
            )
        if self.llm is None or self.loaded_model_path != model_path:
            if not os.path.exists(model_path):
                raise FileNotFoundError(f"Chybí embeddingový model: {model_path}")
            # Než se načte nativní DLL, ověř CPU proti instalačnímu manifestu.
            # Staré/neověřené binárky (zejména AVX-512) zůstanou zablokované.
            from core.cpu_compat import require_compatible_backend
            require_compatible_backend()
            import llama_cpp
            options = {
                "model_path": model_path,
                "embedding": True,
                "n_ctx": 2048,
                "n_threads": 4,
                "verbose": False,
            }
            if model_id.lower().startswith("qwen3-embedding-"):
                # Qwen3-Embedding vyžaduje pooling posledního tokenu.
                options["pooling_type"] = llama_cpp.LLAMA_POOLING_TYPE_LAST
            self.llm = llama_cpp.Llama(**options)
            self.loaded_model_path = model_path
        return self.llm

    def _vytvor_embedding(self, text, typ="document"):
        model_id, _model_path = self._aktivni_model()
        if model_id.lower().startswith("qwen3-embedding-") and typ == "query":
            instrukce = (
                "Given a conversation-memory search query, retrieve relevant "
                "saved information that helps answer the query."
            )
            text = f"Instruct: {instrukce}\nQuery:{text}"
        try:
            llm = self._ziskej_llm()
            vysledek = llm.create_embedding(text)
            return vysledek['data'][0]['embedding']
        except Exception as exc:
            # Nativní backend může opakovaně selhávat. Po první chybě jej
            # v tomto běhu vypneme, aby každá další zpráva nezpůsobovala další
            # pokus o inicializaci/volání vadného nativního modelu.
            self.llm = None
            self.loaded_model_path = None
            self.embedding_error = f"{type(exc).__name__}: {exc}"
            raise

    def _cosine_similarity(self, vec1, vec2):
        # Vypocita kosinovou podobnost dvou vektoru v cistem Pythonu
        dot_product = sum(a * b for a, b in zip(vec1, vec2))
        magnitude1 = math.sqrt(sum(a * a for a in vec1))
        magnitude2 = math.sqrt(sum(b * b for b in vec2))
        if magnitude1 == 0 or magnitude2 == 0:
            return 0.0
        return dot_product / (magnitude1 * magnitude2)

    def uloz(self, text, zdroj="chat", metadata=None):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        hash_id = hashlib.md5(f"{timestamp}{text[:50]}".encode()).hexdigest()[:12]
        doc_id = f"id_{timestamp}_{hash_id}"
        
        soubor = os.path.join(Config.PAMET_DIR, f"{timestamp}_{hash_id}.txt")
        with open(soubor, "w", encoding="utf-8") as f:
            f.write(text)
        
        try:
            embedding = self._vytvor_embedding(text)
            embedding_json = json.dumps(embedding)
            
            model_id, _model_path = self._aktivni_model()
            storage_model_id = self._embedding_storage_id(model_id)
            self.db.execute(
                "INSERT INTO pamet (id, text, zdroj, cas, embedding, embedding_model) VALUES (?, ?, ?, ?, ?, ?)",
                (doc_id, text, zdroj, timestamp, embedding_json, storage_model_id)
            )
            self.db.commit()
        except Exception as e:
            print(f"Chyba pri ukladani do pameti: {e}")

    def hledej(self, dotaz, pocet=5):
        try:
            model_id, _model_path = self._aktivni_model()
            if model_id.lower().startswith("qwen3-embedding-"):
                query_embedding = self._vytvor_embedding(dotaz, typ="query")
            else:
                query_embedding = self._vytvor_embedding(f"search_query: {dotaz}")
            storage_model_id = self._embedding_storage_id(model_id)
            cursor = self.db.execute(
                "SELECT text, embedding FROM pamet WHERE embedding IS NOT NULL AND embedding_model = ?",
                (storage_model_id,),
            )
            vysledky = []
            
            for text, embedding_json in cursor.fetchall():
                embedding = json.loads(embedding_json)
                skore = self._cosine_similarity(query_embedding, embedding)
                vysledky.append((text, skore))
            
            vysledky.sort(key=lambda x: x[1], reverse=True)
            return [text for text, _ in vysledky[:pocet]]
            
        except Exception as e:
            print(f"Chyba pri hledani v pameti: {e}")
            return []

    def preindexuj(self):
        """Přepočítá všechny uložené vzpomínky zvoleným embeddingovým modelem."""
        model_id, _model_path = self._aktivni_model()
        storage_model_id = self._embedding_storage_id(model_id)
        rows = self.db.execute(
            "SELECT id, text FROM pamet WHERE text IS NOT NULL ORDER BY cas, id"
        ).fetchall()
        if not rows:
            return 0
        prepared = []
        for doc_id, text in rows:
            prepared.append((json.dumps(self._vytvor_embedding(text)), storage_model_id, doc_id))
        with self.db:
            self.db.executemany(
                "UPDATE pamet SET embedding = ?, embedding_model = ? WHERE id = ?",
                prepared,
            )
        return len(prepared)

    def ziskej_posledni(self, limit=30):
        import glob
        soubory = sorted(glob.glob(os.path.join(Config.PAMET_DIR, "*.txt")), reverse=True)
        obsah = []
        for soubor in soubory[:limit]:
            try:
                with open(soubor, "r", encoding="utf-8") as f:
                    text = f.read()
                    obsah.append({
                        'soubor': os.path.basename(soubor),
                        'obsah': text[:300] + "..." if len(text) > 300 else text,
                        'delka': len(text)
                    })
            except:
                pass
        return obsah

memory_manager = MemoryManager()