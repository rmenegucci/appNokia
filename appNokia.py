import io
import base64
import requests
import pandas as pd
import seaborn as sns
import matplotlib
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from datetime import datetime, timedelta
from flask import Flask, render_template

# Standard Flask setup
appNokia = Flask(__name__)

# PREVENT GUI ERRORS: specific backend for web servers
matplotlib.use('Agg')

def get_data_and_plots():
    # --- 1. CONFIGURATION ---
    LATITUDE = -21.4729
    LONGITUDE = -47.3630
    CITY_NAME = "Santa Rosa de Viterbo"

    # --- 2. WEATHER API ---
    end_date = datetime.now().date() - timedelta(days=1)
    start_date = end_date - timedelta(days=29)
    
    url_weather = "https://archive-api.open-meteo.com/v1/archive"
    params_weather = {
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "start_date": start_date,
        "end_date": end_date,
        "daily": ["temperature_2m_max", "temperature_2m_min", "temperature_2m_mean", 
                  "precipitation_sum", "relative_humidity_2m_mean"],
        "timezone": "America/Sao_Paulo"
    }

    try:
        response = requests.get(url_weather, params=params_weather)
        response.raise_for_status()
        data = response.json()
        daily_data = data['daily']
        
        df_weather = pd.DataFrame({
            "Date": daily_data['time'],
            "Min Temp (°C)": daily_data['temperature_2m_min'],
            "Avg Temp (°C)": daily_data['temperature_2m_mean'],
            "Max Temp (°C)": daily_data['temperature_2m_max'],
            "Avg Humidity (%)": daily_data['relative_humidity_2m_mean'],
            "Precipitation (mm)": daily_data['precipitation_sum']
        })
        df_weather['Date'] = pd.to_datetime(df_weather['Date'])
    except Exception as e:
        return None, None, f"Error fetching weather: {e}"

    # --- 3. CURRENCY API ---
    url_currency = "https://economia.awesomeapi.com.br/json/daily/USD-BRL/30"

    try:
        response = requests.get(url_currency)
        response.raise_for_status()
        data_curr = response.json()
        df_curr = pd.DataFrame(data_curr)
        
        # Data Prep
        df_curr['timestamp'] = pd.to_datetime(df_curr['timestamp'], unit='s')
        df_exchange = df_curr[['timestamp', 'bid', 'ask', 'high', 'low']].copy()
        df_exchange.columns = ['Date', 'BuyPrice (R$)', 'SellPrice (R$)', 'Max (R$)', 'Min (R$)']
        df_exchange = df_exchange.sort_values(by='Date')
        
        cols = ['BuyPrice (R$)', 'SellPrice (R$)', 'Max (R$)', 'Min (R$)']
        df_exchange[cols] = df_exchange[cols].astype(float)
    except Exception as e:
        return None, None, f"Error fetching currency: {e}"

    # --- 4. MERGE & CLEAN ---
    df_weather['Date'] = df_weather['Date'].dt.normalize()
    df_exchange['Date'] = df_exchange['Date'].dt.normalize()

    df_merged = pd.merge(df_weather, df_exchange, on='Date', how='outer')
    df_merged = df_merged.sort_values('Date')

    # Filling missing data
    cols_finance = ['BuyPrice (R$)', 'SellPrice (R$)', 'Max (R$)', 'Min (R$)']
    df_merged[cols_finance] = df_merged[cols_finance].ffill()

    cols_continuous = ['Min Temp (°C)', 'Avg Temp (°C)', 'Max Temp (°C)', 'Avg Humidity (%)']
    df_merged[cols_continuous] = df_merged[cols_continuous].interpolate(method='linear', limit_direction='both')

    df_merged['Precipitation (mm)'] = df_merged['Precipitation (mm)'].fillna(0)
    df_merged = df_merged.dropna()

    # --- 5. GENERATE PLOTS ---
    
    # PLOT A: Line Chart
    fig1, ax1 = plt.subplots(figsize=(10, 5))
    
    # Left Axis (Price)
    color1 = 'tab:blue'
    ax1.set_xlabel('Date')
    ax1.set_ylabel('Buy Price (R$)', color=color1)
    line1 = ax1.plot(df_merged['Date'], df_merged['BuyPrice (R$)'], color=color1, linewidth=2, marker='o', label='USD Buy Price')
    ax1.tick_params(axis='y', labelcolor=color1)
    ax1.grid(True, alpha=0.3)

    # Right Axis (Temp)
    ax2 = ax1.twinx()
    color2 = 'tab:red'
    ax2.set_ylabel('Avg Temp (°C)', color=color2)
    line2 = ax2.plot(df_merged['Date'], df_merged['Avg Temp (°C)'], color=color2, linewidth=2, linestyle='--', marker='x', label='Avg Temp')
    ax2.tick_params(axis='y', labelcolor=color2)

    # Formatting
    ax1.xaxis.set_major_formatter(mdates.DateFormatter('%d/%m'))
    ax1.xaxis.set_major_locator(mdates.DayLocator(interval=3))
    plt.title(f'USD vs Temp in {CITY_NAME} (Last 30 Days)')
    
    # Legend
    lines = line1 + line2
    labels = [l.get_label() for l in lines]
    ax1.legend(lines, labels, loc='upper left')
    plt.tight_layout()

    # Save Plot A to buffer
    img_buf1 = io.BytesIO()
    plt.savefig(img_buf1, format='png')
    img_buf1.seek(0)
    plot_url_line = base64.b64encode(img_buf1.getvalue()).decode('utf-8')
    plt.close(fig1)

    # PLOT B: Correlation Heatmap
    correlation_matrix = df_merged.corr()
    corr_value = correlation_matrix['BuyPrice (R$)']['Avg Temp (°C)'] # Extract specific value

    fig2, ax = plt.subplots(figsize=(8, 6))
    sns.heatmap(correlation_matrix, annot=True, cmap='coolwarm', fmt=".2f", linewidths=0.5)
    plt.title("Correlation Matrix")
    plt.tight_layout()

    # Save Plot B to buffer
    img_buf2 = io.BytesIO()
    plt.savefig(img_buf2, format='png')
    img_buf2.seek(0)
    plot_url_heatmap = base64.b64encode(img_buf2.getvalue()).decode('utf-8')
    plt.close(fig2)

    return plot_url_line, plot_url_heatmap, round(corr_value, 4)

@appNokia.route('/')
def index():
    line_plot, heatmap_plot, corr_val = get_data_and_plots()
    
    # Pass variables to the HTML template
    return render_template('index.html', 
                           plot_line=line_plot, 
                           plot_heatmap=heatmap_plot, 
                           correlation=corr_val)

if __name__ == '__main__':
    appNokia.run(debug=True)

