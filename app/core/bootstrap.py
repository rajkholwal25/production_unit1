from sqlalchemy import inspect

from ..extensions import db
from ..models import User


def ensure_database_tables(app):
    """Create any ORM tables that are missing (e.g. after partial schema import)."""
    if not app.config.get('DB_ENSURE_TABLES', True):
        return
    try:
        with app.app_context():
            import app.models as _models  # noqa: F401
            from app.models import job_card, job_card_items  # noqa: F401
            from sqlalchemy import inspect, text

            insp = inspect(db.engine)
            existing = set(insp.get_table_names())
            missing = [
                table
                for table in db.Model.metadata.sorted_tables
                if table.name not in existing
            ]
            if missing:
                db.Model.metadata.create_all(db.engine, tables=missing)
                app.logger.info(
                    'Created missing tables: %s',
                    [t.name for t in missing],
                )
            else:
                app.logger.info('Database tables verified (all ORM tables present)')

            # Partial migrations: add columns that older DBs may lack.
            if 'sap_item_mirror' in existing or 'sap_item_mirror' in {t.name for t in missing}:
                insp = inspect(db.engine)
                if 'sap_item_mirror' in insp.get_table_names():
                    cols = {c['name'] for c in insp.get_columns('sap_item_mirror')}
                    if 'default_warehouse' not in cols:
                        with db.engine.begin() as conn:
                            conn.execute(
                                text(
                                    'ALTER TABLE sap_item_mirror '
                                    'ADD COLUMN default_warehouse VARCHAR(20) NULL'
                                )
                            )
                        app.logger.info('Added sap_item_mirror.default_warehouse column')
    except Exception:
        app.logger.exception('ensure_database_tables failed')


def ensure_process_master_seed(app):
    """Upsert Unit 1 process_master rows (EMB, SLT, MET, COT, FG) if missing."""
    if not app.config.get('DB_SEED_PROCESSES', True):
        return
    try:
        with app.app_context():
            from app.models.reference import ProcessMaster
            from app.services.unit1_processes import seed_unit1_process_master

            if ProcessMaster.query.filter_by(process_code='FG', is_active=True).first():
                return
            msg = seed_unit1_process_master()
            app.logger.info('process_master seeded: %s', msg)
    except Exception:
        app.logger.exception('ensure_process_master_seed failed')


def ensure_default_manager(app):
    try:
        with app.app_context():
            user = User.query.filter_by(email='manager@test.com').first()
            if user:
                return
            user = User(
                email='manager@test.com',
                username='manager',
                role='manager',
            )
            user.set_password('test@123')
            db.session.add(user)
            db.session.commit()
            app.logger.info('Created default manager user manager@test.com')
    except Exception:
        pass
