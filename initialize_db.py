from database import init_db
import sqlite3

# Step 1: Initialize tables
init_db()
print("Database tables created (if not exist).")

# Step 2: Insert sample doctors
conn = sqlite3.connect("database.db")
c = conn.cursor()

doctors = [
    ('Dr. A', 'Psychiatrist', '+91 1234567890', 19.0760, 72.8777),
    ('Dr. B', 'Therapist', '+91 9876543210', 28.7041, 77.1025),
    ('Dr. C', 'Counselor', '+91 9123456789', 12.9716, 77.5946)
]

# Insert only if table is empty
c.execute("SELECT COUNT(*) FROM doctors")
count = c.fetchone()[0]

if count == 0:
    c.executemany("INSERT INTO doctors (name, specialty, phone, latitude, longitude) VALUES (?, ?, ?, ?, ?)", doctors)
    conn.commit()
    print("Sample doctors inserted!")
else:
    print("Doctors already exist in database.")

conn.close()
