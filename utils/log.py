import logging

# Create a custom logger
logger = logging.getLogger(__name__)

# Create handlers
#console_handler = logging.StreamHandler()
file_handler = logging.FileHandler('error.log')

# Create a formatter and set the format to include the line number
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s - [Line: %(lineno)d]')

# Add formatter to handlers
#console_handler.setFormatter(formatter)
file_handler.setFormatter(formatter)

# Set the logging level (optional)
logger.setLevel(logging.DEBUG)

# Add handlers to the logger
#logger.addHandler(console_handler)
logger.addHandler(file_handler)
