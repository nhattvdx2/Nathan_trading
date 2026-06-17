# MT5 Demo Connection

This script connects to a MetaTrader 5 demo account and verifies the terminal/account connection.

Important: the official `MetaTrader5` Python package is intended for Windows with MT5 terminal installed. It will usually not install or run directly on macOS/Linux.

## Install On Windows

```powershell
py -m pip install -r requirements-mt5.txt
```

## Option 1: Use An Already Logged-In Terminal

Open MT5, log in to the demo account, then run:

```powershell
py mt5_demo_connect.py --symbols XAUUSD.s
```

## Option 2: Login From The Script

Use environment variables:

```powershell
$env:MT5_LOGIN="12345678"
$env:MT5_PASSWORD="your_demo_password"
$env:MT5_SERVER="YourBroker-Demo"
py mt5_demo_connect.py --symbols XAUUSD.s
```

Or pass arguments:

```powershell
py mt5_demo_connect.py `
  --login 12345678 `
  --server "YourBroker-Demo" `
  --ask-password `
  --symbols XAUUSD.s
```

If MT5 is not installed in the default location, pass the terminal path:

```powershell
py mt5_demo_connect.py `
  --path "C:\Program Files\MetaTrader 5\terminal64.exe" `
  --login 12345678 `
  --server "YourBroker-Demo" `
  --ask-password
```
