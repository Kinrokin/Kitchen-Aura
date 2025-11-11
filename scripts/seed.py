# scripts/seed.py
# FINAL VERSION: Seeds Chef and ProductTaxonomy

import os
import sys
import logging
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy.future import select
from sqlalchemy import func as sql_func # Alias func to avoid conflict

# --- Application-specific imports ---
# Import ALL necessary models
from backend.models import Chef, ProductTaxonomy 
from backend.config import settings
from backend.services.security_service import SecurityService 

# Read config from environment variables
SEED_USER_EMAIL = os.environ.get("SEED_USER_EMAIL", "chef@example.com")
SEED_USER_PASSWORD = os.environ.get("SEED_USER_PASSWORD", "password123")

# Use standard logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
security_service = SecurityService()

async def run_seeder_logic():
    """
    Connects to the database directly and ensures the seed user 
    AND base product taxonomy data exist.
    """
    logging.info("--- Establishing Direct DB Connection for Seeder ---")
    
    engine = create_async_engine(settings.ASYNC_DATABASE_URL, echo=False)
    AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)
    
    try:
        async with AsyncSessionLocal() as session:
            
            # --- Seed Chef (Idempotent) ---
            stmt_chef = select(Chef).where(Chef.email == SEED_USER_EMAIL)
            result_chef = await session.execute(stmt_chef)
            existing_chef = result_chef.scalar_one_or_none()
            
            if existing_chef:
                logging.info(f"👍 Seed user {SEED_USER_EMAIL} already exists.")
            else:
                hashed_password = security_service.hash_password(SEED_USER_PASSWORD)
                new_chef = Chef(
                    email=SEED_USER_EMAIL,
                    hashed_password=hashed_password,
                    is_active=True
                )
                session.add(new_chef)
                logging.info(f"➕ Creating seed user: {SEED_USER_EMAIL}")

            # --- Seed Product Taxonomy (Idempotent) ---
            stmt_tax_count = select(sql_func.count(ProductTaxonomy.taxonomy_id))
            result_tax_count = await session.execute(stmt_tax_count)
            tax_count = result_tax_count.scalar_one()

            if tax_count > 0:
                 logging.info(f"👍 Product Taxonomy table appears seeded ({tax_count} entries). Skipping.")
            else:
                logging.info("➕ Seeding Product Taxonomy table...")
                tax_entries = [
                    # Match IDs used in TaxonomyMock (llm_client.py)
                    ProductTaxonomy(taxonomy_id=1, canonical_name="Whole Milk (Gallon)", parent_category="Dairy", version=1),
                    ProductTaxonomy(taxonomy_id=2, canonical_name="Sourdough Loaf", parent_category="Bakery", version=1),
                    ProductTaxonomy(taxonomy_id=3, canonical_name="Cheddar Cheese Block", parent_category="Dairy", version=1),
                    ProductTaxonomy(taxonomy_id=4, canonical_name="Dozen Large Eggs", parent_category="Dairy", version=1),
                    # Add any other base entries required
                ]
                session.add_all(tax_entries)
                logging.info(f"➕ Added {len(tax_entries)} entries to Product Taxonomy.")

            # --- Commit All Changes ---
            await session.commit()
            logging.info("✅ Seeding transaction committed successfully.")

    except Exception as e:
        logging.error(f"❌ FATAL: Database error during seeding: {e}", exc_info=True)
        sys.exit(1)
        
    finally:
        await engine.dispose()
        
def run_seeder():
    """Entry point for the seeder script."""
    logging.info("--- Pantry Seeder Starting ---")
    
    try:
        asyncio.run(run_seeder_logic())
    except SystemExit: # Allow sys.exit(1) to propagate
        raise
    except Exception as e:
         logging.error(f"❌ Unexpected error running seeder: {e}", exc_info=True)
         sys.exit(1)
         
    logging.info("--- Pantry Seeder Finished ---")

if __name__ == "__main__":
    run_seeder()