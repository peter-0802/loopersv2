from flask import Flask

app = Flask(__name__)
app.secret_key = 'supersecretkey'  # <-- add this if missing

from . import routes