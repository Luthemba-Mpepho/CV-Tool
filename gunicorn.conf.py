# Settings for the web server on Azure. It reads this file by itself. It isn't used on your laptop.
workers = 1    # one copy of the app, so only one program changes the database
threads = 8    # up to 8 people can load a page at the same moment
timeout = 120  # the AI can take a while to answer
