from flask import Flask, send_from_directory, make_response, render_template
from flask_login import LoginManager
from flask_migrate import Migrate
from config import Config
from models import db, Usuario
import os
import json as _json

login_manager = LoginManager()
migrate = Migrate()


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Por favor, faça login para acessar esta página."
    login_manager.login_message_category = "warning"

    # Filtro Jinja2 para deserializar JSON em templates
    @app.template_filter("from_json")
    def from_json_filter(value):
        if not value:
            return []
        try:
            return _json.loads(value)
        except (ValueError, TypeError):
            return []

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Por favor, faça login para acessar esta página."
    login_manager.login_message_category = "warning"

    from routes.auth import auth_bp
    from routes.admin import admin_bp
    from routes.agente import agente_bp
    from routes.api import api_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(agente_bp, url_prefix="/agente")
    app.register_blueprint(api_bp, url_prefix="/api")

    # Serve o Service Worker na raiz para que o scope seja /
    @app.route('/sw.js')
    def sw_root():
        resp = make_response(send_from_directory('static/js', 'sw.js'))
        resp.headers['Service-Worker-Allowed'] = '/'
        resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        resp.headers['Content-Type'] = 'application/javascript'
        return resp

    # Página offline (servida pelo SW quando sem rede e sem cache)
    @app.route('/offline')
    def offline_page():
        return render_template('offline.html')

    # Evita conflito com Alembic: criar tabelas automaticamente apenas quando explicitamente habilitado.
    if app.config.get("AUTO_CREATE_TABLES"):
        with app.app_context():
            db.create_all()

    return app


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(Usuario, int(user_id))


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050, debug=True)
