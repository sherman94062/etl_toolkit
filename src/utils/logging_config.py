"""
Logging configuration for the ETL toolkit
"""

import logging
import sys
from pathlib import Path
from datetime import datetime
from typing import Optional


def setup_logging(
    log_dir: Optional[Path] = None,
    level: int = logging.INFO,
    log_to_file: bool = True,
    log_to_console: bool = True
) -> logging.Logger:
    """
    Configure logging for the ETL toolkit

    Args:
        log_dir: Directory for log files (default: ./logs)
        level: Logging level
        log_to_file: Whether to write logs to file
        log_to_console: Whether to output logs to console

    Returns:
        Configured logger instance
    """
    logger = logging.getLogger('etl_toolkit')
    logger.setLevel(level)
    logger.handlers = []  # Clear any existing handlers

    # Format for log messages
    formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-8s | %(name)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    if log_to_console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

    if log_to_file:
        if log_dir is None:
            log_dir = Path(__file__).parent.parent.parent / 'logs'
        log_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        log_file = log_dir / f'etl_run_{timestamp}.log'

        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

        logger.info(f"Log file: {log_file}")

    return logger


def get_logger(name: str = 'etl_toolkit') -> logging.Logger:
    """Get a logger instance"""
    return logging.getLogger(name)
