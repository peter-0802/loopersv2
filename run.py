from app import app

app.secret_key = 'your-very-secret-key'

if __name__ == '__main__':
    app.run(host='0.0.0.0', debug=True)