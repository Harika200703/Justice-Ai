
from sqlalchemy import inspect, text

from app.db import Base, engine
from app import models


def add_missing_columns(connection, table_name, columns):
    inspector = inspect(connection)

    existing_columns = {
        column["name"]
        for column in inspector.get_columns(table_name)
    }

    for column_name, column_definition in columns.items():

        if column_name not in existing_columns:

            connection.execute(
                text(
                    f"ALTER TABLE {table_name} "
                    f"ADD COLUMN {column_name} "
                    f"{column_definition}"
                )
            )

            print(
                f"[Migration] Added "
                f"{table_name}.{column_name}"
            )


def run_migrations():

    print("[Migration] Starting database migration...")

    # Create tables that do not already exist.
    Base.metadata.create_all(bind=engine)

    with engine.begin() as connection:

        # ==========================================
        # EXTEND CASE RECORDS
        # ==========================================

        case_columns = {

            "jurisdiction":
                "VARCHAR(100) DEFAULT 'India'",

            "court_name":
                "VARCHAR(200)",

            "court_location":
                "VARCHAR(200)",

            "official_case_number":
                "VARCHAR(100)",

            "cnr_number":
                "VARCHAR(50)",

            "judge_name":
                "VARCHAR(200)",

            "complainant_name":
                "VARCHAR(200)",

            "respondent_name":
                "VARCHAR(200)",

            "other_parties":
                "TEXT",

            "advocate_name":
                "VARCHAR(200)",

            "advocate_contact":
                "VARCHAR(200)",

            "assigned_officer":
                "VARCHAR(200)",

            "priority":
                "VARCHAR(20) NOT NULL DEFAULT 'Medium'",

            "filing_date":
                "DATE",

            "next_hearing_date":
                "DATE",

            "deadline_date":
                "DATE",
        }

        add_missing_columns(
            connection,
            "case_records",
            case_columns
        )

        # ==========================================
        # LINK DOCUMENTS TO CASES
        # ==========================================

        document_columns = {

            "case_id":
                "INTEGER REFERENCES case_records(id) "
                "ON DELETE SET NULL",
        }

        add_missing_columns(
            connection,
            "legal_documents",
            document_columns
        )

        # ==========================================
        # LINK CONVERSATIONS TO CASES
        # ==========================================

        conversation_columns = {

            "case_id":
                "INTEGER REFERENCES case_records(id) "
                "ON DELETE SET NULL",
        }

        add_missing_columns(
            connection,
            "chat_conversations",
            conversation_columns
        )

        # ==========================================
        # CREATE INDEXES
        # ==========================================

        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "ix_legal_documents_case_id "
                "ON legal_documents (case_id)"
            )
        )

        connection.execute(
            text(
                "CREATE INDEX IF NOT EXISTS "
                "ix_chat_conversations_case_id "
                "ON chat_conversations (case_id)"
            )
        )

    print("[Migration] Database migration completed.")


if __name__ == "__main__":
    run_migrations()
