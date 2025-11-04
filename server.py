from fastapi import FastAPI, APIRouter, HTTPException, Depends
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone, timedelta
import random
import base64

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Create the main app without a prefix
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Mock SMS storage (in production, use actual SMS service)
sms_codes = {}

# Models
class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    phone: str
    username: str
    public_key: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class UserCreate(BaseModel):
    phone: str
    username: str
    public_key: str

class PhoneVerifyRequest(BaseModel):
    phone: str

class PhoneVerifyCode(BaseModel):
    phone: str
    code: str

class Contact(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    contact_id: str
    contact_phone: str
    contact_username: str
    added_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class ContactAdd(BaseModel):
    user_id: str
    contact_phone: str

class Message(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    sender_id: str
    recipient_id: str
    encrypted_content: str
    message_type: str  # 'snap' or 'chat'
    media_type: Optional[str] = None  # 'text', 'photo', 'video'
    viewed: bool = False
    viewed_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class MessageCreate(BaseModel):
    sender_id: str
    recipient_id: str
    encrypted_content: str
    message_type: str
    media_type: Optional[str] = 'text'

class MessageView(BaseModel):
    message_id: str

class Story(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    user_id: str
    encrypted_content: str
    media_type: str  # 'photo' or 'video'
    views: List[str] = Field(default_factory=list)  # user_ids who viewed
    expires_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc) + timedelta(hours=24))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StoryCreate(BaseModel):
    user_id: str
    encrypted_content: str
    media_type: str

class StoryView(BaseModel):
    story_id: str
    viewer_id: str

# Helper functions
def prepare_for_mongo(data):
    if isinstance(data.get('created_at'), datetime):
        data['created_at'] = data['created_at'].isoformat()
    if isinstance(data.get('added_at'), datetime):
        data['added_at'] = data['added_at'].isoformat()
    if isinstance(data.get('expires_at'), datetime):
        data['expires_at'] = data['expires_at'].isoformat()
    if isinstance(data.get('viewed_at'), datetime):
        data['viewed_at'] = data['viewed_at'].isoformat()
    return data

def parse_from_mongo(item):
    if isinstance(item.get('created_at'), str):
        item['created_at'] = datetime.fromisoformat(item['created_at'])
    if isinstance(item.get('added_at'), str):
        item['added_at'] = datetime.fromisoformat(item['added_at'])
    if isinstance(item.get('expires_at'), str):
        item['expires_at'] = datetime.fromisoformat(item['expires_at'])
    if isinstance(item.get('viewed_at'), str):
        item['viewed_at'] = datetime.fromisoformat(item['viewed_at'])
    return item

# Routes
@api_router.get("/")
async def root():
    return {"message": "Whispr API"}

# Authentication Routes
@api_router.post("/auth/send-code")
async def send_verification_code(request: PhoneVerifyRequest):
    """Mock SMS verification - generates 6-digit code"""
    code = str(random.randint(100000, 999999))
    sms_codes[request.phone] = code
    logging.info(f"Generated code {code} for phone {request.phone}")
    return {"success": True, "message": f"Code sent (Mock: {code})"}

@api_router.post("/auth/verify-code")
async def verify_code(request: PhoneVerifyCode):
    """Verify the SMS code"""
    if request.phone not in sms_codes:
        raise HTTPException(status_code=400, detail="No code sent to this phone")
    
    if sms_codes[request.phone] != request.code:
        raise HTTPException(status_code=400, detail="Invalid code")
    
    # Check if user exists
    user = await db.users.find_one({"phone": request.phone}, {"_id": 0})
    if user:
        parse_from_mongo(user)
        return {"verified": True, "user_exists": True, "user": user}
    
    return {"verified": True, "user_exists": False}

@api_router.post("/auth/register", response_model=User)
async def register_user(user_data: UserCreate):
    """Register new user with public key"""
    # Check if phone already exists
    existing = await db.users.find_one({"phone": user_data.phone})
    if existing:
        raise HTTPException(status_code=400, detail="Phone already registered")
    
    user = User(**user_data.model_dump())
    doc = prepare_for_mongo(user.model_dump())
    await db.users.insert_one(doc)
    return user

@api_router.get("/auth/user/{phone}")
async def get_user_by_phone(phone: str):
    """Get user by phone number"""
    user = await db.users.find_one({"phone": phone}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    parse_from_mongo(user)
    return user

# Contact Routes
@api_router.post("/contacts/add")
async def add_contact(contact_data: ContactAdd):
    """Add a contact by phone number"""
    # Find the contact user
    contact_user = await db.users.find_one({"phone": contact_data.contact_phone}, {"_id": 0})
    if not contact_user:
        raise HTTPException(status_code=404, detail="User not found with this phone number")
    
    # Check if already added
    existing = await db.contacts.find_one({
        "user_id": contact_data.user_id,
        "contact_id": contact_user['id']
    })
    if existing:
        raise HTTPException(status_code=400, detail="Contact already added")
    
    contact = Contact(
        user_id=contact_data.user_id,
        contact_id=contact_user['id'],
        contact_phone=contact_user['phone'],
        contact_username=contact_user['username']
    )
    doc = prepare_for_mongo(contact.model_dump())
    await db.contacts.insert_one(doc)
    return contact

@api_router.get("/contacts/{user_id}")
async def get_contacts(user_id: str):
    """Get all contacts for a user"""
    contacts = await db.contacts.find({"user_id": user_id}, {"_id": 0}).to_list(1000)
    for contact in contacts:
        parse_from_mongo(contact)
    return contacts

# Message Routes
@api_router.post("/messages/send")
async def send_message(message_data: MessageCreate):
    """Send encrypted message"""
    message = Message(**message_data.model_dump())
    
    # For snaps, set expiry
    if message.message_type == 'snap':
        message.expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    
    doc = prepare_for_mongo(message.model_dump())
    await db.messages.insert_one(doc)
    return message

@api_router.get("/messages/{user_id}")
async def get_messages(user_id: str, contact_id: str):
    """Get messages between two users"""
    # Clean up expired snaps first
    now = datetime.now(timezone.utc).isoformat()
    await db.messages.delete_many({
        "message_type": "snap",
        "expires_at": {"$lt": now}
    })
    
    # Get messages
    messages = await db.messages.find({
        "$or": [
            {"sender_id": user_id, "recipient_id": contact_id},
            {"sender_id": contact_id, "recipient_id": user_id}
        ]
    }, {"_id": 0}).to_list(1000)
    
    for msg in messages:
        parse_from_mongo(msg)
    
    return messages

@api_router.post("/messages/view")
async def mark_message_viewed(view_data: MessageView):
    """Mark message as viewed and delete if it's a snap"""
    message = await db.messages.find_one({"id": view_data.message_id}, {"_id": 0})
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    parse_from_mongo(message)
    
    if message.get('message_type') == 'snap':
        # Delete snap after viewing
        await db.messages.delete_one({"id": view_data.message_id})
        return {"deleted": True, "message": "Snap viewed and deleted"}
    else:
        # Mark chat as viewed
        await db.messages.update_one(
            {"id": view_data.message_id},
            {"$set": {"viewed": True, "viewed_at": datetime.now(timezone.utc).isoformat()}}
        )
        return {"deleted": False, "message": "Message marked as viewed"}

@api_router.get("/messages/conversations/{user_id}")
async def get_conversations(user_id: str):
    """Get list of conversations with unread counts"""
    # Get all contacts
    contacts = await db.contacts.find({"user_id": user_id}, {"_id": 0}).to_list(1000)
    
    conversations = []
    for contact in contacts:
        # Get last message
        last_msg = await db.messages.find_one(
            {
                "$or": [
                    {"sender_id": user_id, "recipient_id": contact['contact_id']},
                    {"sender_id": contact['contact_id'], "recipient_id": user_id}
                ]
            },
            {"_id": 0},
            sort=[("created_at", -1)]
        )
        
        # Count unread
        unread_count = await db.messages.count_documents({
            "sender_id": contact['contact_id'],
            "recipient_id": user_id,
            "viewed": False
        })
        
        conversations.append({
            "contact": contact,
            "last_message": parse_from_mongo(last_msg) if last_msg else None,
            "unread_count": unread_count
        })
    
    return conversations

# Story Routes
@api_router.post("/stories/create")
async def create_story(story_data: StoryCreate):
    """Create a new story"""
    story = Story(**story_data.model_dump())
    doc = prepare_for_mongo(story.model_dump())
    await db.stories.insert_one(doc)
    return story

@api_router.get("/stories/{user_id}")
async def get_stories(user_id: str):
    """Get stories from contacts"""
    # Get user's contacts
    contacts = await db.contacts.find({"user_id": user_id}, {"_id": 0}).to_list(1000)
    contact_ids = [c['contact_id'] for c in contacts]
    
    # Clean up expired stories
    now = datetime.now(timezone.utc).isoformat()
    await db.stories.delete_many({"expires_at": {"$lt": now}})
    
    # Get active stories from contacts
    stories = await db.stories.find(
        {"user_id": {"$in": contact_ids}},
        {"_id": 0}
    ).to_list(1000)
    
    for story in stories:
        parse_from_mongo(story)
    
    # Group by user
    grouped_stories = {}
    for story in stories:
        uid = story['user_id']
        if uid not in grouped_stories:
            # Get user info
            user = await db.users.find_one({"id": uid}, {"_id": 0})
            grouped_stories[uid] = {
                "user": user,
                "stories": []
            }
        grouped_stories[uid]['stories'].append(story)
    
    return list(grouped_stories.values())

@api_router.post("/stories/view")
async def view_story(view_data: StoryView):
    """Mark story as viewed by user"""
    story = await db.stories.find_one({"id": view_data.story_id}, {"_id": 0})
    if not story:
        raise HTTPException(status_code=404, detail="Story not found")
    
    # Add viewer to views list
    if view_data.viewer_id not in story.get('views', []):
        await db.stories.update_one(
            {"id": view_data.story_id},
            {"$push": {"views": view_data.viewer_id}}
        )
    
    return {"success": True}

@api_router.get("/stories/my/{user_id}")
async def get_my_stories(user_id: str):
    """Get current user's own stories"""
    now = datetime.now(timezone.utc).isoformat()
    await db.stories.delete_many({"expires_at": {"$lt": now}})
    
    stories = await db.stories.find({"user_id": user_id}, {"_id": 0}).to_list(1000)
    for story in stories:
        parse_from_mongo(story)
    return stories

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

