"""Demonstrate SQLite CRUD without touching the application database."""

from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import DeviceRow


def main() -> None:
    with TemporaryDirectory(prefix="netpulse-crud-") as directory:
        engine = create_engine(f"sqlite:///{Path(directory) / 'demo.db'}")
        try:
            Base.metadata.create_all(bind=engine)
            print("Temporary SQLite demo only; netpulse.db is not modified.")
            with Session(engine) as session, session.begin():
                device = DeviceRow(
                    device_id="DEMO-101",
                    name="demo router",
                    device_type="router",
                    ip_address="192.0.2.1",
                    status="online",
                )
                session.add(device)
                session.flush()
                print("CREATE: session.add() inserts DEMO-101 with status online.")

                query = select(DeviceRow).where(DeviceRow.device_id == "DEMO-101")
                stored = session.scalar(query)
                if stored is None:
                    raise RuntimeError("Created demo device was not found")
                print(f"READ: select() retrieves {stored.device_id}, status={stored.status}.")

                stored.status = "offline"
                session.flush()
                print("UPDATE: assigning status and flushing changes DEMO-101 to offline.")

                session.delete(stored)
                session.flush()
                if session.scalar(query) is not None:
                    raise RuntimeError("Deleted demo device still exists")
                print("DELETE: session.delete() removes DEMO-101; select() returns no row.")
        finally:
            engine.dispose()
    print("Temporary database cleaned up; no public DELETE endpoint is needed.")


if __name__ == "__main__":
    main()
