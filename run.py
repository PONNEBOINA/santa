"""
Startup wrapper.
Run:  python run.py

Env vars:
  MONGO_URI       MongoDB connection string (default: local)
  PORT            TCP port (default 5000)
  ADMIN_PASSWORD  Admin panel password (default admin2026)
  SECRET_KEY      Flask secret (auto-generated if unset)
  FLASK_DEBUG     Set to 1 for debug mode
"""
from app import app, get_db
import os

if __name__ == "__main__":
    get_db()   # connect + seed settings on startup
    port  = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"\n🎄 Secret Santa 2026 running at http://localhost:{port}/")
    print(f"🔐 Admin panel at           http://localhost:{port}/admin\n")
    app.run(host="0.0.0.0", port=port, debug=debug)
