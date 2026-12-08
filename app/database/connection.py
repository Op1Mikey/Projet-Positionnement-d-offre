
import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker

# Charger les variables du fichier .env
load_dotenv()

# Récupérer les paramètres PostgreSQL
DATABASE_URL = URL.create(
    drivername="postgresql+psycopg",
    username=os.getenv("DB_USER"),
    password=os.getenv("DB_PASSWORD"),
    host=os.getenv("DB_HOST"),
    port=int(os.getenv("DB_PORT", "5432")),
    database=os.getenv("DB_NAME"),
)

# Créer le moteur SQLAlchemy
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    echo=False,
)

# Création de session pour effectuer des requêtes
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
)

# Permet a FastAPI de fournir une session PSQL a chaque endpoint
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Tester la connexion
def test_connection():
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT current_database(), current_user")
            )
            print("Connexion SQLAlchemy réussie :", result.fetchone())
    except Exception as error:
        print("Erreur de connexion SQLAlchemy :", error)


if __name__ == "__main__":
    test_connection()
