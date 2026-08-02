# Sweet Shop Billing System

A simple web-based billing app for a sweet shop — runs on the shop PC and can also be opened from a phone on the same WiFi.

## Setup (one-time)

1. Install Python 3 if not already installed.
2. Open a terminal in this folder and install dependencies:
   ```
   pip install -r requirements.txt
   ```
3. Run the app:
   ```
   python app.py
   ```
   This automatically creates `billing.db` (with a few sample products and a
   default login) the first time it runs.

## Login

- Username: `admin`
- Password: `sweetshop123`

Change this after first login — ask me to add a "change password" page if
you'd like one instead of editing the database directly.

## Using it day to day

- On the shop PC, open: **http://localhost:5000**
- On a phone (connected to the same WiFi as the PC), open: **http://<PC's-IP-address>:5000**
  (find the PC's IP with `ipconfig` on Windows or `ifconfig`/`ip a` on Mac/Linux — looks like 192.168.x.x)

## Pages

- **Billing** (`/`) — tap products to add to the bill, adjust quantity, generate & print
- **Products** (`/products`) — add new sweets, set price per kg or per piece, set GST%, enable/disable items
- **Reports** (`/reports`) — see all bills and total sales for any date

## Printing

Bills open in a print-friendly receipt layout. Use the **Print** button:
- Desktop: prints to any connected printer (thermal or regular)
- Mobile: opens the native print/share sheet — can print via a connected printer or save as PDF

## Notes / what's next

- Edit `templates/receipt.html` to put in the actual shop name, address, and phone number.
- The database is a single file: `billing.db`. Back this up regularly (copy it to a USB drive or cloud folder).
- This is v1: billing, products, and daily reports. Natural next steps once this is running smoothly: editable/deletable bills, low-stock alerts, and eventually reusing this same Flask backend for the e-commerce site.
