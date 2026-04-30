from flask import Flask
from config import Config
from database import close_db, init_db


def create_app(config: dict | None = None) -> Flask:
    """Application factory — the only entry-point for creating the Flask app."""
    app = Flask(__name__)
    app.config.from_object(Config)

    if config:
        app.config.update(config)

    # Initialise schema / run migrations on every startup (idempotent)
    init_db(app.config['DB_PATH'])

    # Tear down the request-scoped DB connection after each request
    app.teardown_appcontext(close_db)

    # Register blueprints
    from routes.flights import flights_bp
    from routes.personnel import personnel_bp
    from routes.sap import sap_bp
    from routes.api import api_bp

    app.register_blueprint(flights_bp)
    app.register_blueprint(personnel_bp)
    app.register_blueprint(sap_bp)
    app.register_blueprint(api_bp)

    return app


if __name__ == '__main__':
    create_app().run(debug=True, port=5000)
