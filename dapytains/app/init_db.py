"""
(Re)creates the database and ingests the catalog: `python -m dapytains.app.init_db`

To run once, before the server starts. It is kept out of `wsgi.py` because each gunicorn worker imports that module:
workers would drop and fill the same database at the same time, and a worker restarted later would wipe it in use.
It also has to be a separate process: Saxon, which parses the documents, does not survive a fork.
"""
import os
from dapytains.app.ingest import store_catalog
from dapytains.app.wsgi import app, db
from dapytains.metadata.xml_parser import parse


def init_db():
    with app.app_context():
        db.drop_all()
        db.create_all()

        catalog, _ = parse(os.getenv("DTSCATALOG", "tests/catalog/example-collection.xml"))
        store_catalog(catalog)


if __name__ == "__main__":
    init_db()
