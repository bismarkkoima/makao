"""Starting point for web hosts that run Python apps (cPanel, PythonAnywhere)."""
from app import load_config, make_app

application = make_app(load_config())
