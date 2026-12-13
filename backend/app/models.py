"""Table definitions that match the tables already created in Supabase.
We do NOT call create_all(), the tables exist. These classes only describe them."""
from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, Time, func,
)

from .database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)  # donor | hospital | admin
    is_approved = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=func.now())


class Donor(Base):
    __tablename__ = "donors"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    blood_group = Column(String, nullable=False)
    city = Column(String, nullable=False)
    area = Column(String)
    latitude = Column(Float)
    longitude = Column(Float)
    phone = Column(String)
    dob = Column(Date)
    gender = Column(String)
    last_donation_date = Column(Date)
    is_available = Column(Boolean, default=True)
    email_notifications = Column(Boolean, default=True)  # alert emails (requests, camps)


class Hospital(Base):
    __tablename__ = "hospitals"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    hospital_name = Column(String, nullable=False)
    city = Column(String, nullable=False)
    address = Column(String)
    latitude = Column(Float)
    longitude = Column(Float)
    phone = Column(String)
    license_no = Column(String)


class BloodRequest(Base):
    __tablename__ = "blood_requests"

    id = Column(Integer, primary_key=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id"), nullable=False)
    blood_group = Column(String, nullable=False)
    units_needed = Column(Integer, nullable=False)
    units_fulfilled = Column(Integer, default=0)
    city = Column(String, nullable=False)
    urgency = Column(String)
    required_by = Column(DateTime(timezone=True))
    exact_match_only = Column(Boolean, default=False)
    note = Column(Text)
    status = Column(String, default="Open")
    created_at = Column(DateTime(timezone=True), default=func.now())
    search_radius_km = Column(Float)  # NULL = the default radius; widened by escalation
    escalation_level = Column(Integer, default=0)  # 0 none, 1 reminded, 2 widened, 3 admin alerted
    escalated_at = Column(DateTime(timezone=True))


class RequestResponse(Base):
    __tablename__ = "request_responses"

    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("blood_requests.id"), nullable=False)
    donor_id = Column(Integer, ForeignKey("donors.id"), nullable=False)
    status = Column(String, default="Notified")
    notified_at = Column(DateTime(timezone=True))
    responded_at = Column(DateTime(timezone=True))


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    category = Column(String, nullable=False)
    subject = Column(String, nullable=False)
    status = Column(String, default="Open")
    user_unread = Column(Boolean, default=False)
    admin_unread = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=func.now())
    updated_at = Column(DateTime(timezone=True), default=func.now())


class SupportMessage(Base):
    __tablename__ = "support_messages"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("support_tickets.id"), nullable=False)
    sender = Column(String, nullable=False)  # user | admin
    body = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=func.now())


class Camp(Base):
    __tablename__ = "camps"

    id = Column(Integer, primary_key=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id"), nullable=False)
    title = Column(String, nullable=False)
    venue = Column(String, nullable=False)
    city = Column(String, nullable=False)
    camp_date = Column(Date, nullable=False)
    start_time = Column(Time, nullable=False)
    end_time = Column(Time, nullable=False)
    capacity = Column(Integer, nullable=False)
    notes = Column(Text)
    status = Column(String, default="Open")
    latitude = Column(Float)
    longitude = Column(Float)
    created_at = Column(DateTime(timezone=True), default=func.now())


class CampBooking(Base):
    __tablename__ = "camp_bookings"

    id = Column(Integer, primary_key=True)
    camp_id = Column(Integer, ForeignKey("camps.id"), nullable=False)
    donor_id = Column(Integer, ForeignKey("donors.id"), nullable=False)
    status = Column(String, default="Booked")
    booked_at = Column(DateTime(timezone=True), default=func.now())

class StockEnquiry(Base):
    __tablename__ = "stock_enquiries"

    id = Column(Integer, primary_key=True)
    hospital_id = Column(Integer, ForeignKey("hospitals.id"), nullable=False)
    blood_group = Column(String, nullable=False)
    units_needed = Column(Integer, nullable=False, default=1)
    note = Column(Text)
    radius_km = Column(Float, nullable=False)
    status = Column(String, default="Open")  # Open | Closed
    created_at = Column(DateTime(timezone=True), default=func.now())


class StockReply(Base):
    __tablename__ = "stock_replies"

    id = Column(Integer, primary_key=True)
    enquiry_id = Column(Integer, ForeignKey("stock_enquiries.id"), nullable=False)
    hospital_id = Column(Integer, ForeignKey("hospitals.id"), nullable=False)
    status = Column(String, default="Pending")  # Pending | Available | Unavailable
    units_available = Column(Integer)
    message = Column(Text)
    replied_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), default=func.now())


class AdminAlert(Base):
    __tablename__ = "admin_alerts"

    id = Column(Integer, primary_key=True)
    request_id = Column(Integer, ForeignKey("blood_requests.id"))
    kind = Column(String, nullable=False)
    message = Column(Text, nullable=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=func.now())