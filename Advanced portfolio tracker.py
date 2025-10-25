import yfinance as yf
import pandas as pd
import matplotlib.pyplot as plt
import sqlite3
from datetime import datetime, timedelta
from dataclasses import dataclass
from typing import List, Dict, Optional
import json
from pathlib import Path

@dataclass
class Stock:
    symbol: str
    quantity: float
    purchase_price: float
    purchase_date: str

class PortfolioTracker:
    def __init__(self, db_path: str = "portfolio.db"):
        self.db_path = db_path
        self.init_database()
        
    def init_database(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS portfolio (
                id INTEGER PRIMARY KEY,
                symbol TEXT NOT NULL,
                quantity REAL NOT NULL,
                purchase_price REAL NOT NULL,
                purchase_date TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY,
                symbol TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                threshold REAL NOT NULL,
                active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        conn.commit()
        conn.close()
    
    def add_stock(self, symbol: str, quantity: float, purchase_price: float, purchase_date: str = None):
        if purchase_date is None:
            purchase_date = datetime.now().strftime("%Y-%m-%d")
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO portfolio (symbol, quantity, purchase_price, purchase_date)
            VALUES (?, ?, ?, ?)
        ''', (symbol.upper(), quantity, purchase_price, purchase_date))
        conn.commit()
        conn.close()
        print(f"✓ Added {quantity} shares of {symbol} at ${purchase_price}")
    
    def set_price_alert(self, symbol: str, alert_type: str, threshold: float):
        if alert_type not in ['high', 'low']:
            raise ValueError("Alert type must be 'high' or 'low'")
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO alerts (symbol, alert_type, threshold)
            VALUES (?, ?, ?)
        ''', (symbol.upper(), alert_type, threshold))
        conn.commit()
        conn.close()
        print(f"✓ Alert set: {symbol} {alert_type} at ${threshold}")
    
    def get_portfolio(self) -> pd.DataFrame:
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("SELECT symbol, quantity, purchase_price, purchase_date FROM portfolio", conn)
        conn.close()
        return df
    
    def get_current_prices(self, symbols: List[str]) -> Dict[str, float]:
        prices = {}
        for symbol in symbols:
            try:
                data = yf.Ticker(symbol)
                prices[symbol] = data.info.get('currentPrice', 0)
            except:
                prices[symbol] = None
        return prices
    
    def calculate_performance(self) -> pd.DataFrame:
        portfolio = self.get_portfolio()
        if portfolio.empty:
            return pd.DataFrame()
        
        symbols = portfolio['symbol'].unique()
        current_prices = self.get_current_prices(symbols)
        
        results = []
        for _, row in portfolio.iterrows():
            symbol = row['symbol']
            current_price = current_prices.get(symbol)
            
            if current_price:
                cost_basis = row['quantity'] * row['purchase_price']
                current_value = row['quantity'] * current_price
                gain_loss = current_value - cost_basis
                gain_loss_pct = (gain_loss / cost_basis * 100) if cost_basis > 0 else 0
                
                results.append({
                    'Symbol': symbol,
                    'Quantity': row['quantity'],
                    'Buy Price': row['purchase_price'],
                    'Current Price': current_price,
                    'Cost Basis': cost_basis,
                    'Current Value': current_value,
                    'Gain/Loss': gain_loss,
                    'Gain/Loss %': gain_loss_pct
                })
        
        return pd.DataFrame(results)
    
    def check_alerts(self):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        alerts = cursor.execute("SELECT symbol, alert_type, threshold FROM alerts WHERE active=1").fetchall()
        conn.close()
        
        prices = self.get_current_prices([a[0] for a in alerts])
        
        for symbol, alert_type, threshold in alerts:
            current_price = prices.get(symbol)
            if current_price:
                if alert_type == 'high' and current_price >= threshold:
                    print(f"🚨 ALERT: {symbol} reached ${current_price} (≥ ${threshold})")
                elif alert_type == 'low' and current_price <= threshold:
                    print(f"🚨 ALERT: {symbol} dropped to ${current_price} (≤ ${threshold})")
    
    def plot_performance(self):
        perf = self.calculate_performance()
        if perf.empty:
            print("No portfolio data to plot")
            return
        
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
        
        ax1.pie(perf['Current Value'], labels=perf['Symbol'], autopct='%1.1f%%')
        ax1.set_title('Portfolio Composition')
        
        colors = ['green' if x > 0 else 'red' for x in perf['Gain/Loss %']]
        ax2.bar(perf['Symbol'], perf['Gain/Loss %'], color=colors)
        ax2.set_title('Gain/Loss %')
        ax2.axhline(y=0, color='black', linestyle='-', linewidth=0.5)
        ax2.set_ylabel('Percentage (%)')
        
        plt.tight_layout()
        plt.show()
    
    def print_summary(self):
        perf = self.calculate_performance()
        if perf.empty:
            print("Portfolio is empty")
            return
        
        total_cost = perf['Cost Basis'].sum()
        total_value = perf['Current Value'].sum()
        total_gain = total_value - total_cost
        total_gain_pct = (total_gain / total_cost * 100) if total_cost > 0 else 0
        
        print("\n" + "="*80)
        print("PORTFOLIO SUMMARY")
        print("="*80)
        print(perf.to_string(index=False))
        print("="*80)
        print(f"Total Cost Basis:  ${total_cost:,.2f}")
        print(f"Total Value:       ${total_value:,.2f}")
        print(f"Total Gain/Loss:   ${total_gain:,.2f} ({total_gain_pct:.2f}%)")
        print("="*80 + "\n")

if __name__ == "__main__":
    tracker = PortfolioTracker()
    
    tracker.add_stock("AAPL", 10, 150.00, "2024-01-15")
    tracker.add_stock("GOOGL", 5, 140.00, "2024-02-20")
    tracker.add_stock("MSFT", 8, 380.00, "2024-03-10")
    
    tracker.set_price_alert("AAPL", "high", 200)
    tracker.set_price_alert("AAPL", "low", 120)
    
    tracker.print_summary()
    
    tracker.check_alerts()
    
    tracker.plot_performance()
