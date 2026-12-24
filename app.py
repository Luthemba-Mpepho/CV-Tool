from flask import Flask

app = Flask(__name__)


@app.route("/")
def home():
    return "<h1>CV Tool</h1><p>It works!</p>"


if __name__ == "__main__":
    app.run(debug=True)