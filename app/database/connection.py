"""MongoDB connection handling (Motor async driver) with index bootstrap."""
import logging

from motor.motor_asyncio import AsyncIOMotorClient

from .. import config

logger = logging.getLogger("krushimitra.db")


def _build_client() -> AsyncIOMotorClient:
    """Create the Motor client without letting an invalid URI crash the app at import time."""
    try:
        return AsyncIOMotorClient(
            config.MONGODB_URI,
            serverSelectionTimeoutMS=8000,
            uuidRepresentation="standard",
        )
    except Exception as exc:
        # A malformed or placeholder URI (e.g. the .env.example template) must not
        # prevent the API from starting. Fall back to a local client that simply
        # stays unreachable until a valid MONGODB_URI is provided.
        logger.error(
            "Invalid MONGODB_URI (%s...): %s. Falling back to local MongoDB; "
            "set a valid MongoDB Atlas connection string in backend/.env.",
            config.MONGODB_URI.split("@")[-1][:40],
            exc,
        )
        return AsyncIOMotorClient(
            "mongodb://localhost:27017",
            serverSelectionTimeoutMS=3000,
            uuidRepresentation="standard",
        )


client: AsyncIOMotorClient = _build_client()
db = client[config.MONGODB_DB]


def get_database():
    """FastAPI dependency returning the application database handle."""
    return db


async def ping() -> bool:
    try:
        await client.admin.command("ping")
        return True
    except Exception as exc:  # pragma: no cover - depends on environment
        logger.error("MongoDB unreachable: %s", exc)
        return False


async def init_indexes() -> None:
    try:
        await db.users.create_index("email", unique=True)
        await db.users.create_index("mobile", unique=True)
        await db.users.create_index([("role", 1), ("created_at", -1)])
        await db.products.create_index([("owner_id", 1), ("name", 1)])
        await db.products.create_index([("owner_id", 1), ("category", 1)])
        await db.products.create_index([("owner_id", 1), ("quantity", 1)])
        await db.products.create_index([("owner_id", 1), ("expiry_date", 1)])
        await db.stock_movements.create_index([("owner_id", 1), ("created_at", -1)])
        await db.stock_movements.create_index("product_id")
        await db.purchases.create_index([("owner_id", 1), ("purchase_date", -1)])
        await db.sales.create_index([("owner_id", 1), ("sale_date", -1)])
        await db.expenses.create_index([("owner_id", 1), ("expense_date", -1)])
        await db.expenses.create_index([("owner_id", 1), ("category", 1)])
        await db.audit_logs.create_index([("owner_id", 1), ("created_at", -1)])
        await db.suppliers.create_index([("owner_id", 1), ("name", 1)])
        await db.customers.create_index([("owner_id", 1), ("name", 1)])
        logger.info("MongoDB indexes ready on database '%s'", config.MONGODB_DB)
    except Exception as exc:  # pragma: no cover
        logger.error("Index creation failed: %s", exc)
