import os
from flask import Flask
from config import Config
from database.db import close_db, init_db
from database.seed import seed_database
from routes.admin_api import admin_api_bp
from routes.auth import auth_bp
from routes.pages import pages_bp
from routes.student_api import student_api_bp


def create_app(test_config=None):
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
        if "SQLITE_PATH" in test_config:
            Config.SQLITE_PATH = test_config["SQLITE_PATH"]

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    init_db()
    seed_database()

    app.teardown_appcontext(close_db)

    app.register_blueprint(pages_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_api_bp)
    app.register_blueprint(admin_api_bp)

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host="127.0.0.1", port=5000, debug=True)
