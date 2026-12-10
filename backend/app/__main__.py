from . import create_app


def main() -> None:
    app = create_app()
    app.run(port=app.config["FLASK_PORT"], debug=app.debug, load_dotenv=False)


if __name__ == "__main__":
    main()
