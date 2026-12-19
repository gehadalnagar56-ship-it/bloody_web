CREATE TABLE IF NOT EXISTS Banks (
    bank_id SERIAL PRIMARY KEY,
    bank_name TEXT NOT NULL,
    city TEXT NOT NULL,
    address TEXT,
    phone TEXT
);

CREATE TABLE IF NOT EXISTS Hospitals (
    hospital_id SERIAL PRIMARY KEY,
    hospital_name TEXT NOT NULL,
    city TEXT NOT NULL,
    address TEXT,
    phone TEXT
);

CREATE TABLE IF NOT EXISTS Blood_Types (
    type_id SERIAL PRIMARY KEY,
    type_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS Donors (
    donor_id SERIAL PRIMARY KEY,
    donor_name TEXT NOT NULL,
    phone TEXT
);

CREATE TABLE IF NOT EXISTS Users (
    user_id SERIAL PRIMARY KEY,
    bank_id INTEGER REFERENCES Banks(bank_id),
    hospital_id INTEGER REFERENCES Hospitals(hospital_id),
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    account_status TEXT NOT NULL DEFAULT 'Pending',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP::text,
    CHECK (role IN ('Bank_Staff', 'Hospital_Staff', 'System_Admin')),
    CHECK (
        (role = 'Bank_Staff' AND bank_id IS NOT NULL AND hospital_id IS NULL)
        OR
        (role = 'Hospital_Staff' AND bank_id IS NULL AND hospital_id IS NOT NULL)
        OR
        (role = 'System_Admin' AND bank_id IS NULL AND hospital_id IS NULL)
    ),
    CHECK (account_status IN ('Pending', 'Approved', 'Rejected')),
    CHECK (role != 'System_Admin' OR account_status = 'Approved')
);

CREATE TABLE IF NOT EXISTS Bank_Stock (
    bank_id INTEGER NOT NULL REFERENCES Banks(bank_id),
    type_id INTEGER NOT NULL REFERENCES Blood_Types(type_id),
    quantity INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (bank_id, type_id),
    CHECK (quantity >= 0)
);

CREATE TABLE IF NOT EXISTS Hospital_Stock (
    hospital_id INTEGER NOT NULL REFERENCES Hospitals(hospital_id),
    type_id INTEGER NOT NULL REFERENCES Blood_Types(type_id),
    quantity INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (hospital_id, type_id),
    CHECK (quantity >= 0)
);

CREATE TABLE IF NOT EXISTS Requests (
    request_id SERIAL PRIMARY KEY,
    hospital_id INTEGER NOT NULL REFERENCES Hospitals(hospital_id),
    type_id INTEGER NOT NULL REFERENCES Blood_Types(type_id),
    created_by INTEGER NOT NULL REFERENCES Users(user_id),
    accepted_by INTEGER REFERENCES Banks(bank_id),
    quantity INTEGER NOT NULL,
    urgency TEXT NOT NULL DEFAULT 'routine',
    contact_phone TEXT,
    notes TEXT,
    request_date TEXT DEFAULT CURRENT_TIMESTAMP::text,
    status TEXT NOT NULL DEFAULT 'Pending',
    CHECK (quantity > 0),
    CHECK (urgency IN ('routine', 'urgent', 'critical')),
    CHECK (status IN ('Pending', 'Approved', 'Fulfilled', 'Cancelled')),
    CHECK (
        (status = 'Pending' AND accepted_by IS NULL)
        OR
        (status IN ('Approved', 'Fulfilled') AND accepted_by IS NOT NULL)
        OR
        status = 'Cancelled'
    )
);

CREATE INDEX IF NOT EXISTS idx_requests_hospital_date
    ON Requests (hospital_id, request_date);

CREATE INDEX IF NOT EXISTS idx_requests_status_date
    ON Requests (status, request_date);

CREATE TABLE IF NOT EXISTS Transfers (
    transfer_id SERIAL PRIMARY KEY,
    request_id INTEGER UNIQUE REFERENCES Requests(request_id),
    from_bank INTEGER NOT NULL REFERENCES Banks(bank_id),
    to_bank INTEGER REFERENCES Banks(bank_id),
    to_hospital INTEGER REFERENCES Hospitals(hospital_id),
    type_id INTEGER NOT NULL REFERENCES Blood_Types(type_id),
    created_by INTEGER NOT NULL REFERENCES Users(user_id),
    quantity INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'Pending',
    created_at TEXT DEFAULT CURRENT_TIMESTAMP::text,
    CHECK (quantity > 0),
    CHECK (status IN ('Pending', 'Approved', 'Completed', 'Cancelled', 'Rejected'))
);
