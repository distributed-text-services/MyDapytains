import os
from dapytains.app.app import app, db
from dotenv_flow import dotenv_flow

dotenv_flow(os.getenv("SERVER_ENV", "prod"))

# Each gunicorn worker imports this module: it must not write to the database (see init_db.py)
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv("DATABASE_URI", "sqlite:///../app.db")
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)

if __name__ == "__main__":
    app.run(
        debug=("prod" != os.getenv("SERVER_ENV", "prod")),
        host=os.getenv("SERVER_HOST", "0.0.0.0"),
        port=os.getenv("SERVER_PORT", 5000),
    )
