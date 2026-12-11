-- Medical Camp App — MySQL Schema
-- Run: mysql -u root -p medical_camp < schema.sql

CREATE DATABASE IF NOT EXISTS medical_camp CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE medical_camp;

-- Locations (normalized ward/pincode)
CREATE TABLE IF NOT EXISTS locations (
    loc_id INT AUTO_INCREMENT PRIMARY KEY,
    pincode VARCHAR(10) NOT NULL,
    area_ward VARCHAR(100) NOT NULL,
    district VARCHAR(100) DEFAULT 'Tamil Nadu',
    UNIQUE KEY uq_loc (pincode, area_ward)
) ENGINE=InnoDB;

-- Users (all roles)
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    phone VARCHAR(15) NOT NULL UNIQUE,
    password_hash VARCHAR(256),
    role ENUM('ADMIN','DOCTOR','PATIENT') NOT NULL DEFAULT 'PATIENT',
    is_active TINYINT(1) DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Patients
CREATE TABLE IF NOT EXISTS patients (
    patient_id VARCHAR(12) PRIMARY KEY,     -- e.g. MCP-20240001
    user_id INT NOT NULL,
    dob DATE,
    blood_group VARCHAR(5),
    loc_id INT,
    chronic_conditions TEXT,                -- JSON array: ["diabetes","hypertension"]
    allergies TEXT,
    consent_given TINYINT(1) DEFAULT 0,
    consent_date DATETIME,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (loc_id) REFERENCES locations(loc_id)
) ENGINE=InnoDB;

-- Doctors
CREATE TABLE IF NOT EXISTS doctors (
    doctor_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    specialization VARCHAR(100),
    reg_number VARCHAR(50) UNIQUE,
    assigned_area VARCHAR(150),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Camps
CREATE TABLE IF NOT EXISTS camps (
    camp_id INT AUTO_INCREMENT PRIMARY KEY,
    camp_date DATE NOT NULL,
    day_type ENUM('WED','SAT') NOT NULL,
    loc_id INT NOT NULL,
    venue VARCHAR(200),
    status ENUM('scheduled','published','completed','cancelled') DEFAULT 'scheduled',
    created_by INT,
    published_at DATETIME,
    sms_sent_count INT DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (loc_id) REFERENCES locations(loc_id),
    FOREIGN KEY (created_by) REFERENCES users(user_id)
) ENGINE=InnoDB;

-- Camp–Doctor assignment
CREATE TABLE IF NOT EXISTS camp_doctors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    camp_id INT NOT NULL,
    doctor_id INT NOT NULL,
    UNIQUE KEY uq_cd (camp_id, doctor_id),
    FOREIGN KEY (camp_id) REFERENCES camps(camp_id),
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id)
) ENGINE=InnoDB;

-- Medicine stock
CREATE TABLE IF NOT EXISTS medicine_stock (
    med_id INT AUTO_INCREMENT PRIMARY KEY,
    med_name VARCHAR(150) NOT NULL,
    category VARCHAR(100),
    unit VARCHAR(20) DEFAULT 'tablet',
    low_stock_threshold INT DEFAULT 50,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- Medicine batches (FEFO — First Expiry First Out)
CREATE TABLE IF NOT EXISTS medicine_batches (
    batch_id INT AUTO_INCREMENT PRIMARY KEY,
    med_id INT NOT NULL,
    batch_number VARCHAR(50),
    stock_qty INT NOT NULL DEFAULT 0,
    expiry_date DATE NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (med_id) REFERENCES medicine_stock(med_id)
) ENGINE=InnoDB;

-- Consultations
CREATE TABLE IF NOT EXISTS consultations (
    visit_id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id VARCHAR(12) NOT NULL,
    doctor_id INT,
    camp_id INT,
    visit_datetime DATETIME DEFAULT CURRENT_TIMESTAMP,
    bp_systolic INT,
    bp_diastolic INT,
    sugar DECIMAL(6,2),
    weight DECIMAL(5,2),
    temperature DECIMAL(4,1),
    diagnosis TEXT,
    notes TEXT,
    status ENUM('waiting','in_consultation','done') DEFAULT 'waiting',
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
    FOREIGN KEY (doctor_id) REFERENCES doctors(doctor_id),
    FOREIGN KEY (camp_id) REFERENCES camps(camp_id)
) ENGINE=InnoDB;

-- Prescriptions
CREATE TABLE IF NOT EXISTS prescriptions (
    presc_id INT AUTO_INCREMENT PRIMARY KEY,
    visit_id INT NOT NULL,
    batch_id INT NOT NULL,
    quantity INT NOT NULL,
    dosage_instruction VARCHAR(200),
    FOREIGN KEY (visit_id) REFERENCES consultations(visit_id),
    FOREIGN KEY (batch_id) REFERENCES medicine_batches(batch_id)
) ENGINE=InnoDB;

-- SMS Log
CREATE TABLE IF NOT EXISTS sms_log (
    sms_id INT AUTO_INCREMENT PRIMARY KEY,
    camp_id INT,
    patient_id VARCHAR(12),
    phone VARCHAR(15) NOT NULL,
    message TEXT NOT NULL,
    status ENUM('sent','failed','mock') DEFAULT 'mock',
    template_used VARCHAR(50),
    lang ENUM('en','ta') DEFAULT 'en',
    sent_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (camp_id) REFERENCES camps(camp_id),
    FOREIGN KEY (patient_id) REFERENCES patients(patient_id)
) ENGINE=InnoDB;

-- Audit Log
CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT,
    action VARCHAR(100),
    table_name VARCHAR(50),
    record_id VARCHAR(50),
    details TEXT,
    ip_address VARCHAR(45),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
) ENGINE=InnoDB;
