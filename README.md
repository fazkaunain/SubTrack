
# SubTrack – Subscription and Renewal Tracker

## Project Overview

SubTrack is a web-based subscription management application developed to help users manage their subscriptions and track upcoming renewal dates.

The application allows users to maintain their subscription details, monitor expenses, and receive notifications about upcoming and overdue renewals.

## Technologies Used

### Frontend
- HTML
- CSS
- JavaScript

### Backend
- Python
- Flask

### Database
- SQLite
- SQL

### Libraries and Tools
- Flask-WTF
- Werkzeug
- Jinja2
- Visual Studio Code

## Features

- User registration and login
- Password hashing
- User-specific subscription management
- Add, edit, and delete subscriptions
- Automatic next renewal date calculation
- Dashboard with subscription summaries
- Monthly and yearly expense tracking
- Search and filter subscriptions
- Renewal tracking
- Notifications for upcoming and overdue renewals
- CSRF protection

## Project Structure

```text
SubTrack/
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
├── templates/
├── app.py
├── requirements.txt
├── README.md
└── .gitignore
```

## Installation and Setup

1. Clone or download the project.
2. Open the project folder in VS Code.
3. Create a virtual environment:

   python -m venv .venv

4. Activate the virtual environment:

   .venv\Scripts\activate

5. Install the required libraries:

   pip install -r requirements.txt

6. Run the application:

   python app.py

7. Open the following address in your browser:

   http://127.0.0.1:5000/

## Database

SubTrack uses SQLite as its database. The application stores user account information and subscription records in a local database.

## Project Purpose

This project was developed as a Software Engineering mini-project to understand and implement frontend development, backend development, database integration, and application functionality.
