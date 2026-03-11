1. Product Overview

DealHunt is a web-based product price comparison platform that helps users find the best price for a product across multiple e-commerce websites.

Users can input product information in three different ways:

Product Name (Text)

Product URL (Link)

Product Image

The system processes the input, extracts the product information, and searches multiple e-commerce platforms to return comparable products along with their pricing data.

DealHunt provides:

Product price comparison

Ratings and delivery details

Historical price trends

Price alert notifications via email

The goal is to help users make informed purchasing decisions and get the best deals available online.

2. Objectives
Primary Objectives

Allow users to easily search products across multiple platforms.

Provide accurate price comparison.

Show price history trends.

Notify users when price drops to a target value.

Secondary Objectives

Improve shopping decision efficiency.

Reduce time spent comparing across multiple sites.

Provide a modern and intuitive user experience.

3. Target Users
1. Online Shoppers

People who want to find the lowest price for products.

2. Deal Hunters

Users who track price drops before purchasing.

3. Budget-Conscious Buyers

Users who want alerts when products reach a desired price.

4. Key Features
4.1 User Authentication

Users must sign up or log in to use the platform.

Authentication Methods

Email + Password Signup

Email + Password Login

Google Authentication (OAuth)

User Account Features

Profile management

View search history

Manage price alerts

4.2 Dashboard

After login, the user is redirected to the DealHunt Dashboard.

The dashboard allows users to input product details using multiple input methods.

Input Options

1️⃣ Product Name

Example: iPhone 15 Pro

2️⃣ Product URL

Example: Amazon or Flipkart product page

3️⃣ Product Image

Upload product image

System detects product name using image processing.

5. Product Search Pipeline (Backend Flow)

User submits input.

Backend processes input.

System converts input into a normalized product name.

Product name is used to search across supported websites.

Scraping engine collects product data.

Data is processed and ranked.

Results returned to the user dashboard.

6. Scraping & Data Extraction

The platform will scrape product data from multiple e-commerce websites.

Tools Used

ScrapDo (proxy scraping service)

Tabling (data extraction)

BeautifulSoup (HTML parsing)

Data Extracted

For each product:

Product Name

Price

Rating

Delivery Date

Product Link

Website Source

7. Search Results Output

The system returns a list of matching products.

Each result card will display:

Product Name

Price

Rating

Estimated Delivery Date

Platform Name (Amazon, Flipkart, etc.)

Product Link

Product Image

Users can compare multiple listings easily.

8. Price History Graph

For each product, DealHunt will display a price history chart.

Graph Data

Historical price throughout the year

Price fluctuations over time

Visualization

Line graph showing:

X-axis → Date

Y-axis → Price

Purpose:

Help users understand price trends

Identify best buying time

9. Price Alert System

Users can set a target price for a product.

Workflow

User selects a product.

User enters desired price.

System stores alert request.

Background job monitors price periodically.

If price ≤ target price:

Email notification is sent.

Notification Content

Email will contain:

Product name

Current price

Purchase link

10. User Dashboard Menu

At the top-right corner, a user menu will be available.

Menu Options

Profile

View and edit user details

History

View previously searched products

About Us

Information about DealHunt

Logout

Secure logout

11. UI / UX Design
Design Style

Modern and minimal UI.

Color Theme

Primary Color: Yellow

Secondary Color: White

UI Principles

Clean layout

Fast navigation

Card-based product display

Responsive design

Layout Structure

Header

Logo (DealHunt)

Search bar

User profile menu (top-right)

Main Section

Product input area

Results display grid

Product Cards

Image

Price

Rating

Delivery date

Buy link

12. Tech Stack
Backend

Django (Python)

Frontend

HTML

CSS

JavaScript

Scraping

ScrapDo

BeautifulSoup

Tabling

Authentication

Django Auth

Google OAuth

Database

PostgreSQL / SQLite

Email Notifications

SMTP / SendGrid

13. System Architecture (High Level)

User
↓
Frontend (HTML / CSS / JS)
↓
Django Backend API
↓
Processing Layer
↓
Scraping Engine
↓
Data Processing
↓
Database
↓
Response to User Dashboard

14. Non-Functional Requirements
Performance

Product search response < 5 seconds

Scalability

Able to handle thousands of users

Security

Secure authentication

Protection against scraping blocks

Data encryption

Reliability

Continuous monitoring of price alerts

15. Success Metrics

Number of active users

Number of product searches per day

Price alerts created

Email alert engagement

Conversion clicks to e-commerce sites

16. Future Enhancements

Potential upgrades:

AI product matching

Browser extension for price comparison

Mobile app

Wishlist system

Telegram/WhatsApp price alerts

AI recommendation engine

17. Risks & Challenges
Scraping Challenges

Website anti-bot protections

Rate limiting

Changing HTML structure

Data Accuracy

Product matching errors

Price inconsistencies

Legal Considerations

Website scraping policies

Data usage compliance


technology- django , html css , js and google auth and , postgresql .