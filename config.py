# config.py
import os
import json

class Config:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    PAMET_DIR = os.path.join(BASE_DIR, "pamet")
    API_KLICE_DIR = os.path.join(BASE_DIR, "api_klic")
    DATA_DIR = os.path.join(BASE_DIR, "data")
    MODELY_DIR = os.path.join(BASE_DIR, "modely")
    AUXILIARY_MODELS_DIR = os.path.join(MODELY_DIR, "auxiliary")
    EMBEDDINGS_DIR = os.path.join(AUXILIARY_MODELS_DIR, "embeddings")
    CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

    @classmethod
    def init_dirs(cls):
        for path in [cls.PAMET_DIR, cls.API_KLICE_DIR, cls.DATA_DIR, cls.MODELY_DIR,
                     cls.AUXILIARY_MODELS_DIR, cls.EMBEDDINGS_DIR,
                     os.path.join(cls.DATA_DIR, "artifacts")]:
            os.makedirs(path, exist_ok=True)

        # Zachovej existující instalace: starý Nomic soubor přesuň do nové
        # oddělené složky pouze tehdy, pokud tam ještě není.
        legacy_model = os.path.join(cls.MODELY_DIR, "nomic-embed-text-v1.5.Q8_0.gguf")
        new_model = os.path.join(cls.EMBEDDINGS_DIR, os.path.basename(legacy_model))
        if os.path.isfile(legacy_model) and not os.path.exists(new_model):
            try:
                os.replace(legacy_model, new_model)
            except OSError:
                pass

    @classmethod
    def dostupne_embedding_modely(cls):
        cls.init_dirs()
        modely = []
        koreny = [cls.EMBEDDINGS_DIR]
        legacy_nomic = os.path.join(cls.MODELY_DIR, "nomic-embed-text-v1.5.Q8_0.gguf")
        if os.path.isfile(legacy_nomic):
            koreny.append(cls.MODELY_DIR)
        for root in koreny:
            if not os.path.isdir(root):
                continue
            for nazev in sorted(os.listdir(root)):
                cesta = os.path.join(root, nazev)
                if (os.path.isfile(cesta) and nazev.lower().endswith(".gguf")
                        and "mmproj" not in nazev.lower()
                        and (root == cls.EMBEDDINGS_DIR or nazev == "nomic-embed-text-v1.5.Q8_0.gguf")):
                    modely.append({"id": nazev, "nazev": nazev,
                                   "cesta": cesta, "velikost": os.path.getsize(cesta)})
        unikatni = {}
        for model in modely:
            unikatni.setdefault(model["id"], model)
        return list(unikatni.values())

    @classmethod
    def nacti(cls):
        vychozi = {
            "system_prompt": "Jsi užitečný asistent. Odpovídej česky, stručně a výstižně. Používej přirozenou češtinu bez zbytečných formalit.",
            "vychozi_model": "gemini",
            "embedding_model": "nomic-embed-text-v1.5.Q8_0.gguf",
            "pristupne_slozky": [],
            "internet": False,
            "smart_search": True,
            "max_vzpominek": 5,
            "pouzit_gpu": False,
            "gpu_vrstev": 25,
            "n_ctx": 2048,
            "n_threads": 4,
            # Samostatné limity konverzace; historie v DB se nikdy nezkracuje.
            "max_query_chars": 40000,
            "max_history_chars": 60000,
            "max_history_messages": 30,
            "max_attachment_context_chars": 30000,
            "cloud_context_tokens": 32768,
            "response_reserve_tokens": 4096
        }
        if os.path.exists(cls.CONFIG_FILE):
            try:
                with open(cls.CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if not isinstance(data, dict):
                        return vychozi
                    for k, v in vychozi.items():
                        if k not in data:
                            data[k] = v
                    return data
            except Exception:
                pass
        return vychozi

    @classmethod
    def uloz(cls, config_data):
        with open(cls.CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config_data, f, indent=2, ensure_ascii=False)
