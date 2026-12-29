"""Application entry point."""

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_ENV", "development").lower() == "development"
    print(f"Exam Seating Arrangement System running on http://127.0.0.1:{port} (DB: {app.config['ACTIVE_DB_BACKEND']})")
    app.run(host="127.0.0.1", port=port, debug=debug)
