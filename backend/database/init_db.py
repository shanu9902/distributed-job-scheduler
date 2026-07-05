import logging
from sqlalchemy.orm import Session
from backend.database.session import engine, Base, SessionLocal
from backend.database.models import (
    User, UserRole, Organization, OrganizationUser, OrgUserRole,
    Project, RetryPolicy, RetryStrategy, Queue
)
from backend.utils.security import get_password_hash

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def seed_db(db: Session):
    # Check if admin user already exists
    admin_email = "admin@scheduler.com"
    admin_user = db.query(User).filter(User.email == admin_email).first()
    
    if admin_user:
        logger.info("Database already seeded.")
        return

    logger.info("Seeding database...")
    
    # 1. Create Admin User
    admin = User(
        email=admin_email,
        password_hash=get_password_hash("adminpass"),
        full_name="System Administrator",
        role=UserRole.ADMIN
    )
    db.add(admin)
    db.flush()  # Generate UUIDs
    
    # 2. Create Default Organization
    org = Organization(
        name="Default Organization"
    )
    db.add(org)
    db.flush()
    
    # 3. Associate Admin with Organization as Owner/Admin
    org_user = OrganizationUser(
        organization_id=org.id,
        user_id=admin.id,
        role=OrgUserRole.ADMIN
    )
    db.add(org_user)
    
    # 4. Create Default Project
    project = Project(
        organization_id=org.id,
        name="System Control",
        description="Core background job automation project."
    )
    db.add(project)
    db.flush()
    
    # 5. Create Default Retry Policy
    retry_policy = RetryPolicy(
        project_id=project.id,
        name="Exponential Backoff Policy",
        strategy=RetryStrategy.EXPONENTIAL,
        max_retries=5,
        base_delay_seconds=2,
        max_delay_seconds=30
    )
    db.add(retry_policy)
    db.flush()
    
    # 6. Create Default Queues
    default_queue = Queue(
        project_id=project.id,
        name="default",
        priority=1,
        concurrency_limit=5,
        retry_policy_id=retry_policy.id,
        is_paused=False
    )
    high_priority_queue = Queue(
        project_id=project.id,
        name="high_priority",
        priority=10,
        concurrency_limit=10,
        retry_policy_id=retry_policy.id,
        is_paused=False
    )
    db.add(default_queue)
    db.add(high_priority_queue)
    
    db.commit()
    logger.info("Database seeding completed successfully.")

def init_database():
    logger.info("Initializing database tables...")
    # Create all tables if they don't exist
    Base.metadata.create_all(bind=engine)
    
    # Run seed
    db = SessionLocal()
    try:
        seed_db(db)
    except Exception as e:
        db.rollback()
        logger.error(f"Error seeding database: {e}")
        raise e
    finally:
        db.close()

if __name__ == "__main__":
    init_database()
