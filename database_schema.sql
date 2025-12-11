CREATE TABLE user (
    user_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(50) UNIQUE NOT NULL,
    password VARCHAR(50) NOT NULL,
    salary FLOAT NOT NULL,
    state VARCHAR(2) NOT NULL,
    monthly_take_home FLOAT
);

CREATE TABLE bucket (
    user_id INTEGER NOT NULL,
    name VARCHAR(100) NOT NULL,
    allocation FLOAT NOT NULL,
    notes VARCHAR(255),
    PRIMARY KEY (user_id, name),
    FOREIGN KEY (user_id) REFERENCES user(user_id)
);
