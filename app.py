# app.py
import os
import sys

# TOTO JE KLÍČOVÉ: Řekne Pythonu, aby hledal moduly ve složce, kde leží app.py
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, render_template, request, abort, send_file
from urllib.parse import urlsplit
from config import Config
from routes import register_routes

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    # Bezpečný výchozí limit; aplikace je v této etapě určena pouze pro localhost.
    app.config['MAX_CONTENT_LENGTH'] = 26 * 1024 * 1024
    
    @app.before_request
    def ochrana_lokalniho_provozu():
        # Aplikace zatím nemá přihlašování; přijímá proto pouze lokální Host.
        if request.host not in {'localhost:5000', '127.0.0.1:5000'}:
            abort(403)
        if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'}:
            origin = request.headers.get('Origin')
            if origin and (urlsplit(origin).scheme != 'http' or urlsplit(origin).netloc != request.host):
                abort(403)

    @app.errorhandler(413)
    def pozadavek_prilis_velky(_error):
        return {'status': 'error', 'zprava': 'Požadavek překračuje limit 26 MB (soubor může mít nejvýše 25 MB).'}, 413

    @app.after_request
    def zaznamenej_chybu_api(response):
        # Zaznamenáme pouze důvod HTTP 400, nikdy obsah dotazu ani tělo požadavku.
        if response.status_code == 400 and request.path.startswith('/api/'):
            data = response.get_json(silent=True)
            if not isinstance(data, dict):
                data = {}
            duvod = data.get('odpoved') or data.get('error') or 'bez podrobností'
            duvod = str(duvod).replace('\\r', ' ').replace('\\n', ' ')[:300]
            print(f"[HTTP 400] {request.method} {request.path}: {duvod}")
        return response

    # Inicializace složek při startu
    Config.init_dirs()
    
    # Registrace všech API endpointů (chat, config, pamet)
    register_routes(app)
    
    # Zobrazení hlavní stránky
    @app.route('/')
    def index():
        return render_template('index.html')

    # Ikona je součástí šablon; Flask ji ve výchozím stavu nehledá v této složce.
    @app.route('/favicon.ico')
    def favicon():
        favicon_path = os.path.join(app.root_path, 'templates', 'favicon.ico')
        if not os.path.isfile(favicon_path):
            abort(404)
        return send_file(
            favicon_path,
            mimetype='image/vnd.microsoft.icon',
            max_age=86400,
        )

    return app

if __name__ == '__main__':
    app = create_app()
    print("=" * 60)
    print("🤖 MojeAI - Portabilní asistent s pamětí (Refaktor v0.2)")
    print("=" * 60)
    print("🌐 Otevři v prohlížeči: http://localhost:5000")
    print("=" * 60)
    app.run(debug=False, host='127.0.0.1', port=5000)