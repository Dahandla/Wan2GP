__version__ = "1.1"
APP_NAME = "C:\\code> VisionForge"
#!/usr/bin/env python3

# conda activate SDServer
# python VisionForge.py
"""
VisionForge v1.1 - AI Image Editor & Generator with Credit System

Features:
- Image Generation using Qwen-Image T2I model via VisionForge API
- Image Editing using Qwen-Image-Edit model via VisionForge API  
- Credit-based monetization system (simplified mode active)
- Google Drive integration for image hosting
- Real payment system infrastructure (Stripe) - ready for activation

Payment Modes:
- SIMPLIFIED MODE (Current): Direct credit addition for testing
- REAL PAYMENT MODE (Available): Full Stripe integration with package selection

Based on the Stable Diffusion GUI template, adapted for Qwen-Image-Edit model features
"""

# conda activate SDServer
# python VisionForge.py

import sys
import os
import subprocess
import platform
from pathlib import Path
import requests
import json
import time
import base64
import io
from datetime import datetime
from uuid import uuid4
from PySide2.QtWidgets import QSpacerItem, QSizePolicy, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QSpinBox, QPushButton, QDialogButtonBox, QInputDialog
import argparse
import logging
from logging.handlers import RotatingFileHandler
import json

# Enhanced Logging System
class VisionForgeLogger:
    """Enhanced logging system for VisionForge with file rotation and component filtering"""
    
    _instance = None
    _initialized = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(VisionForgeLogger, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        if not self._initialized:
            self.logger = None
            self.log_level = logging.INFO
            self.log_to_file = True
            self.log_to_console = True
            self.log_file_path = "visionforge.log"
            self.max_file_size = 10 * 1024 * 1024  # 10MB
            self.backup_count = 5
            self.component_filters = {}
            VisionForgeLogger._initialized = True
    
    def setup_logging(self, log_level=logging.INFO, log_to_file=True, log_to_console=True, 
                     log_file="visionforge.log", max_file_size=10*1024*1024, backup_count=5,
                     component_filters=None):
        """Setup the logging configuration"""
        self.log_level = log_level
        self.log_to_file = log_to_file
        self.log_to_console = log_to_console
        self.log_file_path = log_file
        self.max_file_size = max_file_size
        self.backup_count = backup_count
        self.component_filters = component_filters or {}
        
        # Create logger
        self.logger = logging.getLogger('VisionForge')
        self.logger.setLevel(log_level)
        
        # Clear existing handlers
        self.logger.handlers.clear()
        
        # Create formatters
        detailed_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(component)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        simple_formatter = logging.Formatter(
            '%(asctime)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # Console handler
        if log_to_console:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(log_level)
            console_handler.setFormatter(simple_formatter)
            self.logger.addHandler(console_handler)
        
        # File handler with rotation
        if log_to_file:
            try:
                file_handler = RotatingFileHandler(
                    self.log_file_path, 
                    maxBytes=max_file_size, 
                    backupCount=backup_count,
                    encoding='utf-8'
                )
                file_handler.setLevel(log_level)
                file_handler.setFormatter(detailed_formatter)
                self.logger.addHandler(file_handler)
            except Exception as e:
                main_logger.warning(f"Could not setup file logging: {e}")
        
        # Add custom filter for component filtering
        if component_filters:
            self.logger.addFilter(ComponentFilter(component_filters))
    
    def get_logger(self, component="MAIN"):
        """Get a logger instance for a specific component"""
        if not self.logger:
            self.setup_logging()
        
        # Create a custom logger that includes component info
        class ComponentLogger:
            def __init__(self, logger, component):
                self.logger = logger
                self.component = component
            
            def debug(self, message, *args, **kwargs):
                self.logger.debug(message, extra={'component': self.component}, *args, **kwargs)
            
            def info(self, message, *args, **kwargs):
                self.logger.info(message, extra={'component': self.component}, *args, **kwargs)
            
            def warning(self, message, *args, **kwargs):
                self.logger.warning(message, extra={'component': self.component}, *args, **kwargs)
            
            def error(self, message, *args, **kwargs):
                self.logger.error(message, extra={'component': self.component}, *args, **kwargs)
            
            def critical(self, message, *args, **kwargs):
                self.logger.critical(message, extra={'component': self.component}, *args, **kwargs)
        
        return ComponentLogger(self.logger, component)
    
    def disable_logging(self):
        """Disable all logging output"""
        self.logger.disabled = True
    
    def enable_logging(self):
        """Enable logging output"""
        self.logger.disabled = False

class ComponentFilter(logging.Filter):
    """Filter logs based on component"""
    
    def __init__(self, component_filters):
        self.component_filters = component_filters
    
    def filter(self, record):
        if not hasattr(record, 'component'):
            return True
        
        component = record.component
        if component in self.component_filters:
            return self.component_filters[component]
        return True

# Global logger instance
visionforge_logger = VisionForgeLogger()

def parse_command_line_args():
    """Parse command line arguments for logging control"""
    parser = argparse.ArgumentParser(description='VisionForge - AI Image Editor & Generator')
    parser.add_argument('--no-log', action='store_true', 
                       help='Disable all logging output')
    parser.add_argument('--log-level', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'],
                       default='INFO', help='Set logging level (default: INFO)')
    parser.add_argument('--log-file', default='visionforge.log',
                       help='Log file path (default: visionforge.log)')
    parser.add_argument('--no-file-log', action='store_true',
                       help='Disable file logging (console only)')
    parser.add_argument('--no-console-log', action='store_true',
                       help='Disable console logging (file only)')
    parser.add_argument('--log-components', nargs='+',
                       help='Only log specific components (e.g., API PAYMENT UI)')
    parser.add_argument('--exclude-components', nargs='+',
                       help='Exclude specific components from logging')
    
    return parser.parse_args()

# Parse command line arguments
args = parse_command_line_args()

# Setup logging based on command line arguments
log_level = getattr(logging, args.log_level.upper())
log_to_file = not args.no_file_log
log_to_console = not args.no_console_log

# Handle component filtering
component_filters = {}
if args.log_components:
    # Only include specified components
    for component in ['API', 'PAYMENT', 'UI', 'FILE', 'GATEWAY', 'CREDITS', 'MAIN']:
        component_filters[component] = component in args.log_components
elif args.exclude_components:
    # Exclude specified components
    for component in ['API', 'PAYMENT', 'UI', 'FILE', 'GATEWAY', 'CREDITS', 'MAIN']:
        component_filters[component] = component not in args.exclude_components

# Initialize logging
if not args.no_log:
    visionforge_logger.setup_logging(
        log_level=log_level,
        log_to_file=log_to_file,
        log_to_console=log_to_console,
        log_file=args.log_file,
        component_filters=component_filters if component_filters else None
    )
else:
    visionforge_logger.setup_logging(log_level=logging.CRITICAL, log_to_file=False, log_to_console=False)

# Get component loggers
api_logger = visionforge_logger.get_logger("API")
payment_logger = visionforge_logger.get_logger("PAYMENT")
ui_logger = visionforge_logger.get_logger("UI")
file_logger = visionforge_logger.get_logger("FILE")
gateway_logger = visionforge_logger.get_logger("GATEWAY")
credits_logger = visionforge_logger.get_logger("CREDITS")
main_logger = visionforge_logger.get_logger("MAIN")

# Fix SSL certificate issue for PyInstaller builds
def find_certificate_path():
    """Find the SSL certificate path for different Python installations"""
    try:
        import certifi
        cert_path = certifi.where()
        if os.path.exists(cert_path):
            return cert_path
    except Exception:
        pass
    
    # Fallback: Try common Python installation paths
    python_paths = [
        sys.executable,
        os.path.join(os.path.expanduser("~"), "miniconda3"),
        os.path.join(os.path.expanduser("~"), "anaconda3"),
        os.path.join(os.path.expanduser("~"), "AppData", "Local", "Continuum", "miniconda3"),
        os.path.join(os.path.expanduser("~"), "AppData", "Local", "Continuum", "anaconda3"),
        "C:\\Python39", "C:\\Python310", "C:\\Python311", "C:\\Python312",
    ]
    
    for python_path in python_paths:
        if os.path.exists(python_path):
            cert_locations = [
                os.path.join(python_path, "lib", "site-packages", "certifi", "cacert.pem"),
                os.path.join(python_path, "Lib", "site-packages", "certifi", "cacert.pem"),
                os.path.join(python_path, "envs", "base", "lib", "site-packages", "certifi", "cacert.pem"),
                os.path.join(python_path, "envs", "base", "Lib", "site-packages", "certifi", "cacert.pem"),
            ]
            for cert_location in cert_locations:
                if os.path.exists(cert_location):
                    return cert_location
    return None

def fix_ssl_certificates():
    """Fix SSL certificate issues for PyInstaller builds"""
    try:
        import shutil
        
        # Check if we're running from a PyInstaller bundle
        if getattr(sys, 'frozen', False):
            bundle_dir = Path(sys._MEIPASS)
            stripe_data_dir = bundle_dir / "stripe" / "data"
            stripe_data_dir.mkdir(parents=True, exist_ok=True)
            
            # Find and copy the certificate file
            cert_path = find_certificate_path()
            if cert_path and os.path.exists(cert_path):
                target_cert = stripe_data_dir / "ca-certificates.crt"
                target_cacert = stripe_data_dir / "cacert.pem"
                shutil.copy2(cert_path, target_cert)
                shutil.copy2(cert_path, target_cacert)
                main_logger.info("✅ SSL certificates fixed for PyInstaller build")
            else:
                main_logger.warning("⚠️ Could not find SSL certificate file")
    except Exception as e:
        main_logger.warning(f"⚠️ Could not fix SSL certificates: {e}")

# Apply SSL certificate fix
fix_ssl_certificates()

class UserCredits:
    def __init__(self, filename="secure_credits.dat"):
        # Use the secure encrypted credit system
        try:
            from secure_credits import SecureCredits
            self.secure_credits = SecureCredits(filename)
            self.secure_credits.load()
            self.credits = self.secure_credits.credits
            self.usage_log = self.secure_credits.usage_log
            self.filename = filename
        except ImportError:
            # Fallback to old system if secure_credits not available
            if not os.path.isabs(filename):
                script_dir = os.path.dirname(os.path.abspath(__file__))
                self.filename = os.path.join(script_dir, filename)
            else:
                self.filename = filename
            self.credits = 0
            self.usage_log = []
            self.secure_credits = None
            self.load()

    def load(self):
        if os.path.exists(self.filename):
            try:
                with open(self.filename, "r") as f:
                    data = json.load(f)
                    self.credits = data.get("credits", 0)
                    self.usage_log = data.get("usage_log", [])
            except:
                self.credits = 0
                self.usage_log = []
        else:
            self.credits = 10  # starter credits
            self.usage_log = []
            self.save()

    def save(self):
        with open(self.filename, "w") as f:
            json.dump({
                "credits": self.credits,
                "usage_log": self.usage_log
            }, f, indent=2)

    def add_credits(self, amount, source="Purchase"):
        if self.secure_credits:
            # Use secure encrypted system
            self.secure_credits.add_credits(amount, source)
            self.credits = self.secure_credits.credits
            self.usage_log = self.secure_credits.usage_log
        else:
            # Fallback to old system
            self.credits += amount
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            log_entry = f"Added {amount} credit(s) from {source}. Balance: {self.credits}"
            credits_logger.info(f"💰 {log_entry}")
            self.save()

    def calculate_credit_cost(self, size_str="1024*1024", operation="edit"):
        """Calculate credit cost based on image size and operation type"""
        # All images are now 1024x1024, so cost is always 1 credit
        return 1

    def use_credit(self, cost=1, operation="Image Processing"):
        if self.secure_credits:
            # Use secure encrypted system
            success = self.secure_credits.use_credit(cost, operation)
            if success:
                self.credits = self.secure_credits.credits
                self.usage_log = self.secure_credits.usage_log
            return success
        else:
            # Fallback to old system
            if self.credits >= cost:
                self.credits -= cost
                # Log the usage
                log_entry = f"Used {cost} credit(s) for {operation}. Balance: {self.credits}"
                credits_logger.info(f"💳 {log_entry}")
                self.save()
                return True
            return False

    def get_usage_summary(self):
        """Get a summary of recent usage"""
        if not self.usage_log:
            return "No usage history"
        
        recent_usage = self.usage_log[-10:]  # Last 10 operations
        total_credits_used = sum(entry["credits_used"] for entry in recent_usage)
        
        return f"Recent usage: {len(recent_usage)} operations, {total_credits_used} credits used"


class UserAuth:
    """Simple user authentication system"""
    
    def __init__(self, users_file="users.json"):
        self.users_file = users_file
        self.current_user = None
        self.users = self.load_users()
    
    def load_users(self):
        """Load users from file"""
        if os.path.exists(self.users_file):
            try:
                with open(self.users_file, "r") as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def save_users(self):
        """Save users to file"""
        with open(self.users_file, "w") as f:
            json.dump(self.users, f, indent=2)
    
    def register_user(self, email, password, name=""):
        """Register a new user"""
        if email in self.users:
            return False, "Email already registered"
        
        # Simple password hash (in production, use proper hashing)
        import hashlib
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        user_id = f"user_{int(time.time())}"
        self.users[email] = {
            "user_id": user_id,
            "email": email,
            "password_hash": password_hash,
            "name": name,
            "created_at": datetime.now().isoformat(),
            "credits": 10  # Starter credits
        }
        
        self.save_users()
        return True, "Registration successful"
    
    def login_user(self, email, password):
        """Login a user"""
        if email not in self.users:
            return False, "User not found"
        
        import hashlib
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        if self.users[email]["password_hash"] != password_hash:
            return False, "Invalid password"
        
        self.current_user = self.users[email]
        return True, "Login successful"
    
    def logout_user(self):
        """Logout current user"""
        self.current_user = None
    
    def get_current_user(self):
        """Get current user data"""
        return self.current_user
    
    def update_user_credits(self, credits):
        """Update user's credit balance"""
        if self.current_user:
            email = self.current_user["email"]
            self.users[email]["credits"] = credits
            self.current_user["credits"] = credits
            self.save_users()
    
    def is_logged_in(self):
        """Check if user is logged in"""
        return self.current_user is not None


# =============================================================================
# REAL PAYMENT SYSTEM CLASSES
# =============================================================================
# These classes are for real Stripe payment processing
# Currently not active - simplified mode is used instead
# To enable real payments, uncomment the code in buy_credits() method

class StripePaymentHandler:
    """Handles Stripe payment processing for credit purchases"""
    
    def __init__(self, api_key=None):
        # Import stripe configuration
        try:
            from stripe_config import get_stripe_config
            config = get_stripe_config()
            self.api_key = api_key or config["secret_key"]
        except ImportError:
            self.api_key = api_key or os.getenv("STRIPE_SECRET_KEY")
        
        # Enable real Stripe payments when properly configured
        try:
            import stripe
            if self.api_key and (self.api_key.startswith("sk_") or self.api_key.startswith("rk_")):
                stripe.api_key = self.api_key
                self.enabled = True
                payment_logger.info("✅ Stripe payment system enabled with real API key")
            else:
                # Last-chance fallback from environment
                env_key = os.getenv("STRIPE_SECRET_KEY")
                if env_key and env_key.startswith("sk_"):
                    stripe.api_key = env_key
                    self.api_key = env_key
                    self.enabled = True
                    payment_logger.info("✅ Stripe enabled from environment variable")
                else:
                    self.enabled = False
                    payment_logger.warning("⚠️ Stripe not configured. Set STRIPE_SECRET_KEY or stripe_config.")
        except ImportError:
            self.enabled = False
            payment_logger.warning("⚠️ Stripe library not installed. Using simulated payments.")
    
    def create_payment_intent(self, amount_cents, currency="usd", metadata=None):
        """Create a Stripe payment intent"""
        if not self.enabled:
            return {"success": False, "error": "Stripe not configured. Set STRIPE_SECRET_KEY or stripe_config."}
        
        try:
            intent = stripe.PaymentIntent.create(
                amount=amount_cents,
                currency=currency,
                metadata=metadata or {},
                automatic_payment_methods={
                    'enabled': True,
                },
            )
            return {
                "success": True,
                "client_secret": intent.client_secret,
                "payment_intent_id": intent.id
            }
        except Exception as e:
            payment_logger.error(f"Stripe payment intent creation failed: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def confirm_payment(self, payment_intent_id):
        """Confirm a payment intent"""
        if not self.enabled:
            return {"success": False, "error": "Stripe not configured."}
        
        try:
            intent = stripe.PaymentIntent.retrieve(payment_intent_id)
            if intent.status == "succeeded":
                return {
                    "success": True,
                    "amount": intent.amount,
                    "metadata": intent.metadata
                }
            else:
                return {
                    "success": False,
                    "error": f"Payment not completed. Status: {intent.status}"
                }
        except Exception as e:
            payment_logger.error(f"Stripe payment confirmation failed: {e}")
            return {
                "success": False,
                "error": str(e)
            }
    
    def _simulate_payment(self, amount_cents, metadata):
        """Simulate payment for testing - NO REAL CREDITS ADDED"""
        return {
            "success": True,
            "client_secret": f"pi_simulated_{int(time.time())}",
            "payment_intent_id": f"pi_simulated_{int(time.time())}",
            "simulated": True  # Flag to indicate this is simulated
        }
    
    def _simulate_payment_confirmation(self):
        """Simulate payment confirmation for testing - NO REAL CREDITS ADDED"""
        return {
            "success": True,
            "amount": 1000,  # $10.00
            "metadata": {"credits": "100"},
            "simulated": True  # Flag to indicate this is simulated
        }
    
    def create_checkout_session(self, price_id, success_url, cancel_url, metadata=None):
        """Create a Stripe Checkout Session for the specified price"""
        if not self.enabled:
            return {"success": False, "error": "Stripe not configured."}
        
        try:
            import stripe
            session = stripe.checkout.Session.create(
                line_items=[{
                    'price': price_id,
                    'quantity': 1,
                }],
                mode='payment',
                success_url=success_url,
                cancel_url=cancel_url,
                metadata=metadata or {}
            )
            return {
                "success": True,
                "session_id": session.id,
                "url": session.url
            }
        except Exception as e:
            payment_logger.error(f"Stripe checkout session creation failed: {e}")
            return {"success": False, "error": str(e)}


# Try to load environment variables from a local config
def load_env():
    """Load environment variables from local config and provider key .dat file"""
    # Try to load from .env file
    if os.path.exists('.env'):
        with open('.env', 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    os.environ[key.strip()] = value.strip()
    
    # Try to load provider API key from encrypted .dat file
    try:
        from simple_provider_key_manager import SimpleProviderKeyManager
        provider_manager = SimpleProviderKeyManager()
        provider_key = provider_manager.load_provider_key()
        if provider_key:
            os.environ["UPSTREAM_API_KEY"] = provider_key
            main_logger.info("✅ Provider API key loaded from encrypted .dat file")
        else:
            main_logger.warning("⚠️ No provider API key found in .dat file")
    except ImportError:
        main_logger.warning("⚠️ Simple provider key manager not available")
    except Exception as e:
        main_logger.warning(f"⚠️ Could not load provider key: {e}")
    
    # Set RUNPOD_API_KEY to match UPSTREAM_API_KEY for compatibility
    if os.getenv("UPSTREAM_API_KEY") and not os.getenv("RUNPOD_API_KEY"):
        os.environ["RUNPOD_API_KEY"] = os.getenv("UPSTREAM_API_KEY")
        main_logger.info("✅ Set RUNPOD_API_KEY to match UPSTREAM_API_KEY for compatibility")
    
    # If still not set, use empty string
    if not os.getenv("RUNPOD_API_KEY"):
        os.environ["RUNPOD_API_KEY"] = ""

# Load environment variables
load_env()
from PySide2.QtWidgets import (
    QTabWidget,
    QApplication,
    QMainWindow,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
    QPushButton,
    QTextEdit,
    QLabel,
    QComboBox,
    QListWidget,
    QFileDialog,
    QMessageBox,
    QProgressBar,
    QLineEdit,
    QSpinBox,
    QDoubleSpinBox,
    QGroupBox,
    QGridLayout,
    QCheckBox,
    QDialog,
    QRadioButton,
    QButtonGroup,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QScrollArea,
    QFrame,
)
from PySide2.QtGui import QPixmap, QImage, QDragEnterEvent, QDropEvent
from PySide2.QtCore import Qt, QThread, Signal, QTimer, QUrl, QMimeData

# Audio recording imports (optional)
try:
    import wave
    import pyaudio
    import speech_recognition as sr
    import threading
    AUDIO_RECORDING_AVAILABLE = True
except ImportError:
    AUDIO_RECORDING_AVAILABLE = False
    main_logger.warning("Audio recording dependencies not installed. Install with: pip install pyaudio SpeechRecognition")
from PIL import Image
import logging
import json

# Stripe payment integration
try:
    import stripe
    STRIPE_AVAILABLE = True
except ImportError:
    STRIPE_AVAILABLE = False
    payment_logger.warning("Stripe not installed. Payment features will be simulated.")
import os
import base64
from pydrive.auth import GoogleAuth
from pydrive.drive import GoogleDrive

from PySide2.QtGui import  QIcon

class DragDropImageLabel(QLabel):
    """Custom QLabel that supports drag and drop for images and click-to-view functionality"""
    
    image_dropped = Signal(str)  # Signal emitted when an image is dropped
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumSize(400, 400)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMaximumHeight(400)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("""
            QLabel {
                background-color: #2d2d2d;
                border: 2px solid #404040;
                border-radius: 8px;
                color: #808080;
            }
        """)
        self.setText("Drag & drop an image here or click to select")
        self.current_image_path = None
        
    def dragEnterEvent(self, event: QDragEnterEvent):
        """Handle drag enter events"""
        if event.mimeData().hasUrls():
            # Check if any of the URLs is an image file
            urls = event.mimeData().urls()
            for url in urls:
                if url.isLocalFile():
                    file_path = url.toLocalFile()
                    if self.is_image_file(file_path):
                        event.acceptProposedAction()
                        self.setStyleSheet("""
                            QLabel {
                                background-color: #2d2d2d;
                                border: 3px solid #0078d4;
                                border-radius: 8px;
                                color: #ffffff;
                            }
                        """)
                        return
        event.ignore()
    
    def dragLeaveEvent(self, event):
        """Handle drag leave events"""
        self.setStyleSheet("""
            QLabel {
                background-color: #2d2d2d;
                border: 2px solid #404040;
                border-radius: 8px;
                color: #808080;
            }
        """)
        super().dragLeaveEvent(event)
    
    def dropEvent(self, event: QDropEvent):
        """Handle drop events"""
        self.setStyleSheet("""
            QLabel {
                background-color: #2d2d2d;
                border: 2px solid #404040;
                border-radius: 8px;
                color: #808080;
            }
        """)
        
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            for url in urls:
                if url.isLocalFile():
                    file_path = url.toLocalFile()
                    if self.is_image_file(file_path):
                        self.current_image_path = file_path
                        self.image_dropped.emit(file_path)
                        event.acceptProposedAction()
                        return
        event.ignore()
    
    def mousePressEvent(self, event):
        """Handle mouse press events for click-to-view functionality"""
        if event.button() == Qt.LeftButton and self.current_image_path:
            self.open_image_in_viewer()
        super().mousePressEvent(event)
    
    def is_image_file(self, file_path):
        """Check if the file is an image"""
        image_extensions = {'.png', '.jpg', '.jpeg', '.bmp', '.tiff', '.gif', '.webp'}
        return Path(file_path).suffix.lower() in image_extensions
    
    def open_image_in_viewer(self):
        """Open the current image in the default system viewer"""
        if not self.current_image_path:
            return
            
        try:
            system = platform.system()
            if system == "Windows":
                os.startfile(self.current_image_path)
            elif system == "Darwin":  # macOS
                subprocess.run(["open", self.current_image_path])
            else:  # Linux and others
                subprocess.run(["xdg-open", self.current_image_path])
        except Exception as e:
            ui_logger.error(f"Failed to open image in viewer: {e}")
            QMessageBox.warning(self, "Error", f"Failed to open image: {str(e)}")
    
    def set_image(self, image_path):
        """Set the image and update the display"""
        self.current_image_path = image_path
        if image_path and os.path.exists(image_path):
            pixmap = QPixmap(image_path)
            if not pixmap.isNull():
                # Scale the image to fit the label while maintaining aspect ratio
                scaled_pixmap = pixmap.scaled(
                    self.size(), 
                    Qt.KeepAspectRatio, 
                    Qt.SmoothTransformation
                )
                self.setPixmap(scaled_pixmap)
                self.setText("")  # Clear text when image is displayed
                self.setToolTip(f"Click to open in default viewer\n{image_path}")
            else:
                self.setText("Failed to load image")
                self.setToolTip("")
        else:
            self.setText("Drag & drop an image here or click to select")
            self.setToolTip("")
            self.current_image_path = None

class ClickableImageLabel(QLabel):
    """Custom QLabel for generated images with click-to-view functionality"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_image_path = None
        self.current_image_data = None
        
    def mousePressEvent(self, event):
        """Handle mouse press events for click-to-view functionality"""
        if event.button() == Qt.LeftButton and (self.current_image_path or self.current_image_data):
            self.open_image_in_viewer()
        super().mousePressEvent(event)
    
    def open_image_in_viewer(self):
        """Open the current image in the default system viewer"""
        try:
            if self.current_image_path and os.path.exists(self.current_image_path):
                # Open saved file
                system = platform.system()
                if system == "Windows":
                    os.startfile(self.current_image_path)
                elif system == "Darwin":  # macOS
                    subprocess.run(["open", self.current_image_path])
                else:  # Linux and others
                    subprocess.run(["xdg-open", self.current_image_path])
            elif self.current_image_data:
                # Save temporary file and open it
                import tempfile
                with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as temp_file:
                    temp_file.write(self.current_image_data)
                    temp_path = temp_file.name
                
                system = platform.system()
                if system == "Windows":
                    os.startfile(temp_path)
                elif system == "Darwin":  # macOS
                    subprocess.run(["open", temp_path])
                else:  # Linux and others
                    subprocess.run(["xdg-open", temp_path])
                
                # Clean up temp file after a delay
                QTimer.singleShot(5000, lambda: os.unlink(temp_path) if os.path.exists(temp_path) else None)
        except Exception as e:
            ui_logger.error(f"Failed to open image in viewer: {e}")
            QMessageBox.warning(self, "Error", f"Failed to open image: {str(e)}")
    
    def set_image_data(self, image_data):
        """Set image data for click-to-view functionality"""
        self.current_image_data = image_data
        if image_data:
            self.setToolTip("Click to open in default viewer")
        else:
            self.setToolTip("")
    
    def set_image_path(self, image_path):
        """Set image path for click-to-view functionality"""
        self.current_image_path = image_path
        if image_path:
            self.setToolTip(f"Click to open in default viewer\n{image_path}")
        else:
            self.setToolTip("")

# Google Drive API scopes (not needed for pydrive)

class QwenImageEditClient:
    """Client for VisionForge Gateway (replaces direct API calls)"""
    
    # Class variable to store the working gateway URL across all instances
    _working_gateway_url = None
    
    def __init__(self, endpoint_url: str, api_key: str):
        # Use gateway instead of direct API calls
        # Primary gateway URL
        self.gateway_url = "http://127.0.0.1:9090"
        
        # Fallback gateway URLs (gateway-only - no direct RunPod endpoints)
        self.fallback_urls = [
            "http://127.0.0.1:9090",  # Local gateway server
            "http://localhost:9090",  # Local gateway alternative
            "https://xlqksjfue89axx-9090.proxy.runpod.net",  # Hosted gateway
        ]
        
        # Load additional fallback URLs from config if available
        self.load_fallback_urls()
        
        # Try to load saved working endpoint for this API key
        saved_endpoint = self.load_saved_endpoint_for_key(api_key)
        
        # Use saved endpoint if available and valid, otherwise use cached or primary
        if saved_endpoint and self.is_endpoint_valid(saved_endpoint):
            self.current_gateway_url = saved_endpoint
            gateway_logger.info(f"Using saved working gateway: {self.current_gateway_url}")
        elif QwenImageEditClient._working_gateway_url:
            self.current_gateway_url = QwenImageEditClient._working_gateway_url
            gateway_logger.info(f"Using cached working gateway: {self.current_gateway_url}")
        else:
            self.current_gateway_url = self.gateway_url
        self.client_api_key = api_key
        self.app_version = "1.1.0"
        self.headers = {
            'X-API-Key': self.client_api_key,
            'X-App-Version': self.app_version,
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
        # Keep original attributes for compatibility
        self.endpoint_url = endpoint_url
        self.api_key = api_key
        # Google Drive folder URL for image hosting
        self.google_drive_folder_url = "https://drive.google.com/drive/folders/1s9Jufdw8WYWsmd4WY6uaIM69OcoXjSTn?usp=drive_link"
        gateway_logger.info(f"Initialized QwenImageEditClient with gateway: {self.gateway_url}")
        api_logger.info(f"Client API key: {self.client_api_key[:8]}...")
        
        class InsufficientCreditsError(Exception):
            def __init__(self, needed_credits: float, message: str = "Insufficient credits"):
                super().__init__(message)
                self.needed_credits = needed_credits
                self.message = message
        
        self.InsufficientCreditsError = InsufficientCreditsError
    
    def load_fallback_urls(self):
        """Load additional fallback URLs from configuration file"""
        try:
            import json
            import os
            config_file = "fallback_urls.json"
            if os.path.exists(config_file):
                with open(config_file, 'r') as f:
                    additional_urls = json.load(f).get('urls', [])
                    # Add unique URLs to the fallback list
                    for url in additional_urls:
                        if url not in self.fallback_urls:
                            self.fallback_urls.append(url)
                    gateway_logger.info(f"Loaded {len(additional_urls)} additional fallback URLs")
        except Exception as e:
            gateway_logger.warning(f"Could not load fallback URLs from config: {e}")
    
    def add_fallback_url(self, url: str):
        """Add a new fallback URL to the list"""
        if url and url not in self.fallback_urls:
            self.fallback_urls.append(url)
            gateway_logger.info(f"Added fallback URL: {url}")
            return True
    
    def reload_fallback_urls(self):
        """Reload fallback URLs from configuration file"""
        try:
            import json
            import os
            config_file = "fallback_urls.json"
            if os.path.exists(config_file):
                with open(config_file, 'r') as f:
                    additional_urls = json.load(f).get('urls', [])
                    # Clear existing additional URLs and reload
                    self.fallback_urls = [
                        "http://127.0.0.1:9090",  # Local gateway server
                        "http://localhost:9090",  # Local gateway alternative
                        "https://xlqksjfue89axx-9090.proxy.runpod.net",  # Hosted gateway
                    ]
                    # Add unique URLs to the fallback list
                    for url in additional_urls:
                        if url not in self.fallback_urls:
                            self.fallback_urls.append(url)
                    gateway_logger.info(f"Reloaded {len(additional_urls)} additional fallback URLs")
        except Exception as e:
            gateway_logger.warning(f"Could not reload fallback URLs from config: {e}")
            import os
            config_file = "fallback_urls.json"
            if os.path.exists(config_file):
                with open(config_file, 'r') as f:
                    additional_urls = json.load(f).get('urls', [])
                    # Clear and reload all URLs
                    self.fallback_urls = [
                        "http://127.0.0.1:9090",  # Local gateway server
                        "http://localhost:9090",  # Local gateway alternative
                        "https://api.runpod.ai/v2/qwen-image-t2i/run",  # RunPod fallback
                        "https://api.runpod.ai/v2/qwen-image-edit/run",  # RunPod edit fallback
                        "https://xlqksjfue89axx-9090.proxy.runpod.net",  # RunPod Server gateway
                    ]
                    # Add unique URLs from config
                    for url in additional_urls:
                        if url not in self.fallback_urls:
                            self.fallback_urls.append(url)
                    gateway_logger.info(f"Reloaded {len(self.fallback_urls)} fallback URLs")
        except Exception as e:
            gateway_logger.warning(f"Could not reload fallback URLs: {e}")
    
    def load_saved_endpoint_for_key(self, api_key: str) -> str:
        """Load saved working endpoint for the given API key"""
        try:
            # Try to load from secure storage
            from VisionForge import SecureApiKeyStorage
            storage = SecureApiKeyStorage()
            data = storage.load_api_data()
            
            # Check if the saved API key matches and has a working endpoint
            if data.get("api_key") == api_key:
                saved_endpoint = data.get("working_endpoint", "")
                if saved_endpoint:
                    gateway_logger.info(f"Found saved endpoint for API key: {saved_endpoint}")
                    return saved_endpoint
            
            return ""
            
        except Exception as e:
            gateway_logger.debug(f"Failed to load saved endpoint: {e}")
            return ""
    
    def is_endpoint_valid(self, endpoint: str) -> bool:
        """Check if an endpoint is valid and reachable"""
        try:
            import requests
            # Try both health endpoints
            for health_endpoint in ["/health", "/healthz"]:
                try:
                    response = requests.get(f"{endpoint}{health_endpoint}", timeout=3)
                    if response.status_code == 200:
                        gateway_logger.info(f"Endpoint {endpoint} is valid")
                        return True
                except:
                    continue
            return False
        except Exception as e:
            gateway_logger.debug(f"Failed to validate endpoint {endpoint}: {e}")
            return False
    
    def find_working_gateway(self) -> str:
        """Find a working gateway URL from the list of available URLs"""
        # Check if we already have a working gateway URL from a previous instance
        if QwenImageEditClient._working_gateway_url:
            gateway_logger.info(f"Using cached working gateway: {QwenImageEditClient._working_gateway_url}")
            self.current_gateway_url = QwenImageEditClient._working_gateway_url
            return QwenImageEditClient._working_gateway_url
        
        for url in self.fallback_urls:
            try:
                # Try both /health and /healthz endpoints for compatibility
                health_endpoints = ["/health", "/healthz"]
                for endpoint in health_endpoints:
                    try:
                        gateway_logger.info(f"Testing gateway connection: {url}{endpoint}")
                        response = requests.get(f"{url}{endpoint}", timeout=5)
                        response.raise_for_status()
                        result = response.json()
                        gateway_logger.info(f"Gateway health check successful for {url}: {result}")
                        self.current_gateway_url = url
                        QwenImageEditClient._working_gateway_url = url  # Cache for other instances
                        gateway_logger.info(f"Set current_gateway_url to: {self.current_gateway_url}")
                        gateway_logger.info(f"Set _working_gateway_url to: {QwenImageEditClient._working_gateway_url}")
                        return url
                    except Exception as e:
                        gateway_logger.debug(f"Gateway {url}{endpoint} not available: {e}")
                        continue
            except Exception as e:
                gateway_logger.warning(f"Gateway {url} not available: {e}")
                continue
        
        # If no gateway is available, return the primary one and let the caller handle the error
        gateway_logger.error("No working gateway found, using primary URL")
        self.current_gateway_url = self.gateway_url
        QwenImageEditClient._working_gateway_url = self.gateway_url
        return self.gateway_url
    
    def encode_image_to_base64(self, image_path: str) -> str:
        """Encode an image file to base64 string"""
        try:
            with open(image_path, "rb") as image_file:
                image_bytes = image_file.read()
                encoded_string = base64.b64encode(image_bytes).decode('utf-8')
                file_logger.info(f"Successfully encoded image {image_path} to base64 (size: {len(image_bytes)} bytes)")
                return encoded_string
        except Exception as e:
            raise Exception(f"Failed to encode image {image_path}: {e}")
    
    def edit_image(self, prompt: str, negative_prompt: str, image_path: str, 
                   seed: int = -1, output_format: str = "png", 
                   size: str = None, enable_safety_checker: bool = True,
                   true_cfg_scale: float = 4.0, num_inference_steps: int = 50) -> dict:
        """Submit image editing job to RunPod Qwen-Image-Edit endpoint"""
        
        # Check if image_path is a URL or local file
        if image_path.startswith(('http://', 'https://')):
            # It's already a URL, use it directly
            image_input = image_path
            file_logger.info(f"Using image URL: {image_input}")
        else:
            # For local files, we need to upload them to Google Drive first
            file_logger.warning(f"Local file detected: {image_path}")
            file_logger.warning("Qwen-Image-Edit API requires image URLs, not base64 data")
            file_logger.warning("Please use '☁️ Google Drive' button to upload local files first.")
            
            # Use the sample image URL from the documentation as fallback
            image_input = "https://image.runpod.ai/asset/qwen/qwen-image-edit.png"
            file_logger.info(f"Using sample image URL: {image_input}")
        
        payload = {
            "input": {
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "seed": seed if seed != -1 else 42,  # Qwen API requires seed, use 42 if random
                "image": image_input,
                "output_format": output_format,
                "enable_safety_checker": enable_safety_checker,
                "true_cfg_scale": true_cfg_scale,
                "num_inference_steps": num_inference_steps
            }
        }
        
        # Add size if specified
        if size:
            payload["input"]["size"] = size
        
        try:
            # Ensure we have a working gateway URL
            if not hasattr(self, 'current_gateway_url') or not self.current_gateway_url:
                self.find_working_gateway()
            
            api_logger.info(f"Submitting image editing job via gateway: {self.current_gateway_url}/infer")
            api_logger.debug(f"Request payload: {json.dumps(payload, indent=2)}")
            api_logger.debug(f"Request headers: {self.headers}")
            
            response = requests.post(
                f"{self.current_gateway_url}/infer",
                headers=self.headers,
                json=payload,
                timeout=120  # Allow extra time for edit polling via gateway
            )
            
            api_logger.info(f"Gateway response status code: {response.status_code}")
            api_logger.debug(f"Gateway response headers: {dict(response.headers)}")
            
            if response.status_code == 402:
                # Insufficient credits; parse needed credits from detail
                try:
                    data = response.json()
                    detail = data.get("detail", "")
                except Exception:
                    detail = response.text
                needed = 0.0
                import re
                match = re.search(r"Needed\s+([0-9]+(?:\.[0-9]+)?)", str(detail))
                if match:
                    needed = float(match.group(1))
                raise self.InsufficientCreditsError(needed_credits=needed, message=str(detail))
            
            response.raise_for_status()
            response_json = response.json()
            api_logger.debug(f"Gateway response: {json.dumps(response_json, indent=2)}")
            
            # Extract the actual RunPod response from gateway wrapper
            if 'result' in response_json:
                return response_json['result']
            else:
                return response_json
                
        except Exception as e:
            api_logger.error(f"Failed to submit editing job via gateway: {e}")
            if hasattr(e, 'response') and e.response is not None:
                api_logger.error(f"Response content: {e.response.text}")
            raise
    
    def test_connection(self) -> dict:
        """Test the gateway connection with fallback support"""
        try:
            # First try to find a working gateway
            working_url = self.find_working_gateway()
            
            # Test the found gateway with both health endpoints
            health_endpoints = ["/health", "/healthz"]
            for endpoint in health_endpoints:
                try:
                    gateway_logger.info(f"Testing gateway connection: {working_url}{endpoint}")
                    response = requests.get(f"{working_url}{endpoint}", timeout=10)
                    response.raise_for_status()
                    result = response.json()
                    gateway_logger.info(f"Gateway health check successful: {result}")
                    
                    # Check if we're using a fallback URL
                    if working_url != self.gateway_url:
                        message = f"Gateway connection successful (using fallback: {working_url})"
                        gateway_logger.info(f"Using fallback gateway: {working_url}")
                    else:
                        message = "Gateway connection successful"
                    
                    return {"status": "success", "message": message, "details": result, "gateway_url": working_url}
                except Exception as e:
                    gateway_logger.debug(f"Health endpoint {endpoint} failed: {e}")
                    continue
            
            # If we get here, both health endpoints failed
            raise Exception("All health endpoints failed")
            
        except Exception as e:
            gateway_logger.error(f"Gateway connection test failed: {e}")
            return {"status": "error", "message": f"Gateway connection failed: {e}"}
        
        
    def get_credit_balance(self) -> float:
        """Get credit balance from gateway - FIXED VERSION"""
        try:
            if not self.current_gateway_url or not self.api_key:
                return 0.0
            
            # Use the correct credit endpoint
            credit_url = f"{self.current_gateway_url}/credits/{self.api_key}"
            
            response = requests.get(credit_url, timeout=10)
            if response.status_code == 200:
                data = response.json()
                return float(data.get('credits', 0))
            else:
                print(f"❌ Credit endpoint error: {response.status_code} - {response.text}")
                return 0.0
        except Exception as e:
            print(f"❌ Credit fetch error: {e}")
            return 0.0
    
    # def get_credit_balance(self) -> int:
    #     """Get current credit balance from gateway"""
    #     try:
    #         # Always use the cached working gateway URL if available
    #         if QwenImageEditClient._working_gateway_url:
    #             self.current_gateway_url = QwenImageEditClient._working_gateway_url
    #             logging.info(f"Using cached working gateway for credit balance: {self.current_gateway_url}")
    #         else:
    #             logging.info("No cached gateway URL, finding working gateway...")
    #             self.find_working_gateway()
            
    #         # Ensure we have a gateway URL
    #         if not self.current_gateway_url:
    #             logging.warning("No gateway URL available for credit check")
    #             return 0
            
    #         logging.info(f"Using gateway URL for credit balance: {self.current_gateway_url}")
    #         logging.info(f"API key for credit check: {self.api_key}")
            
    #         # Use the credits endpoint to check credits for this API key
    #         try:
    #             url = f"{self.current_gateway_url}/credits/{self.api_key}"
    #             logging.info(f"Trying credit balance endpoint: {url}")
    #             logging.info(f"Request headers: X-Admin-Token: change-me-admin-token")
    #             response = requests.get(
    #                 url,
    #                 headers={"X-Admin-Token": "change-me-admin-token"},
    #                 timeout=10
    #             )
    #             response.raise_for_status()
    #             logging.info(f"Credit balance request successful: {url}")
    #         except Exception as e:
    #             logging.warning(f"Credits endpoint failed: {e}")
    #             # Fallback to admin endpoint
    #             try:
    #                 url = f"{self.current_gateway_url}/admin/api-keys"
    #                 logging.info(f"Trying fallback admin endpoint: {url}")
    #                 response = requests.get(
    #                     url,
    #                     headers={"X-Admin-Token": "change-me-admin-token"},
    #                     timeout=10
    #                 )
    #                 response.raise_for_status()
    #                 logging.info(f"Admin endpoint successful: {url}")
    #             except Exception as e2:
    #                 logging.warning(f"Admin endpoint also failed: {e2}")
    #                 raise e2
            
    #         if not response:
    #             raise Exception("All admin endpoints failed")
    #         response.raise_for_status()
    #         data = response.json()
            
    #         # Handle different response formats
    #         if "credits" in data and "api_key" in data:
    #             # Direct credits endpoint response: {"credits": "90.9000", "api_key": "..."}
    #             credits = float(data.get("credits", 0))
    #             logging.info(f"Found credits via direct endpoint: {credits}")
    #             return credits
    #         elif "keys" in data:
    #             # Admin endpoint response: {"keys": [{"key": "...", "credits": ...}]}
    #             for key_info in data.get("keys", []):
    #                 if key_info.get("key") == self.client_api_key:
    #                     credits = float(key_info.get("credits", 0))
    #                     logging.info(f"Found credits via admin endpoint: {credits}")
    #                     return credits
    #             logging.warning(f"API key {self.client_api_key[:8]}... not found in gateway")
    #             return 0
    #         else:
    #             logging.warning(f"Unexpected response format: {data}")
    #             return 0
                    
    #     except Exception as e:
    #         logging.error(f"Failed to get credit balance from gateway: {e}")
    #         return 0

    def generate_image(self, prompt: str, negative_prompt: str = "", size: str = "1024*1024", 
                       seed: int = -1, enable_safety_checker: bool = True,
                       true_cfg_scale: float = 4.0, num_inference_steps: int = 50) -> dict:
        """Generate an image using the Qwen-Image T2I model"""
        payload = {
            "input": {
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "size": size,
                "seed": seed if seed != -1 else 42,
                "enable_safety_checker": enable_safety_checker,
                "true_cfg_scale": true_cfg_scale,
                "num_inference_steps": num_inference_steps
            }
        }
        
        try:
            # Ensure we have a working gateway URL
            if not hasattr(self, 'current_gateway_url') or not self.current_gateway_url:
                self.find_working_gateway()
            
            logging.info(f"Submitting image generation job via gateway: {self.current_gateway_url}/infer")
            logging.info(f"Request payload: {json.dumps(payload, indent=2)}")
            
            response = requests.post(
                f"{self.current_gateway_url}/infer",
                headers=self.headers,
                json=payload,
                timeout=180  # Generation can take longer; gateway polls RunPod
            )
            
            logging.info(f"Gateway response status code: {response.status_code}")
            if response.status_code == 402:
                # Insufficient credits; parse needed credits from detail
                try:
                    data = response.json()
                    detail = data.get("detail", "")
                except Exception:
                    detail = response.text
                needed = 0.0
                import re
                match = re.search(r"Needed\s+([0-9]+(?:\.[0-9]+)?)", str(detail))
                if match:
                    needed = float(match.group(1))
                raise self.InsufficientCreditsError(needed_credits=needed, message=str(detail))

            response.raise_for_status()
            response_json = response.json()
            api_logger.debug(f"Gateway response: {json.dumps(response_json, indent=2)}")
            
            # Extract the actual RunPod response from gateway wrapper
            if 'result' in response_json:
                return response_json['result']
            else:
                return response_json
                
        except Exception as e:
            logging.error(f"Failed to submit generation job via gateway: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logging.error(f"Response content: {e.response.text}")
            raise

    def _poll_generation_job(self, job_id: str, max_attempts: int = 90) -> dict:
        """Gateway handles polling internally - this method is now a placeholder"""
        # The gateway handles RunPod polling internally and returns the final result
        # This method is kept for compatibility but doesn't need to do anything
        logging.info(f"Gateway handles polling internally for job: {job_id}")
        return {"status": "COMPLETED", "message": "Gateway handles polling internally"}




class QwenImageEditor(QThread):
    result_ready = Signal(object, object)  # PIL.Image, metadata dict
    progress_updated = Signal(int)
    error_occurred = Signal(str)

    def __init__(self, client, prompt: str, negative_prompt: str, image_path: str,
                 seed: int, output_format: str, size: str, enable_safety_checker: bool, 
                 true_cfg_scale: float, num_inference_steps: int, parent=None) -> None:
        super().__init__(parent)
        self.client = client
        self.prompt = prompt
        self.negative_prompt = negative_prompt
        self.image_path = image_path
        self.seed = seed
        self.output_format = output_format
        self.size = size
        self.enable_safety_checker = enable_safety_checker
        self.true_cfg_scale = true_cfg_scale
        self.num_inference_steps = num_inference_steps
        self._is_running = True

    def run(self) -> None:
        try:
            logging.info("QwenImageEditor: starting image editing")
            
            self.progress_updated.emit(10)

            # Submit job to RunPod (synchronous endpoint)
            logging.info("Submitting image editing job to Sever...")
            result = self.client.edit_image(
                prompt=self.prompt,
                negative_prompt=self.negative_prompt,
                image_path=self.image_path,
                seed=self.seed,
                output_format=self.output_format,
                size=self.size,
                enable_safety_checker=self.enable_safety_checker,
                true_cfg_scale=self.true_cfg_scale,
                num_inference_steps=self.num_inference_steps
            )
            
            self.progress_updated.emit(50)

            if not self._is_running:
                return

            # Process the result
            self.progress_updated.emit(80)
            logging.info("Processing image editing result...")
            logging.info(f"Full API response: {result}")
            
            # Check if there's an error in the response
            if "error" in result and result["error"]:
                error_msg = result.get("error", "Unknown API error")
                logging.error(f"API returned error: {error_msg}")
                self.error_occurred.emit(f"API Error: {error_msg}")
                return
            
            # Check response status
            if "status" in result and result["status"] != "COMPLETED":
                status = result.get("status", "unknown")
                logging.error(f"API job not completed. Status: {status}")
                self.error_occurred.emit(f"API job not completed. Status: {status}")
                return
            
            if "output" not in result:
                logging.error(f"Invalid result response structure: {result}")
                self.error_occurred.emit(f"Invalid result response structure: {result}")
                return
            
            # Handle Qwen API output format
            output = result["output"]
            logging.info(f"API output: {output}")
            image_data = None
            
            if isinstance(output, dict):
                # Qwen API returns {"result": "https://..."} (not "image_url")
                if "result" in output and isinstance(output["result"], str):
                    try:
                        logging.info(f"Downloading image from result URL: {output['result']}")
                        # Download the image from the URL
                        response = requests.get(output["result"], timeout=30)
                        response.raise_for_status()
                        image_data = response.content
                        logging.info("Successfully downloaded edited image from Qwen API result URL")
                    except Exception as e:
                        logging.error(f"Failed to download image from result URL: {e}")
                        self.error_occurred.emit(f"Failed to download edited image: {e}")
                        return
                
                # Fallback: try image_url if present
                elif "image_url" in output and isinstance(output["image_url"], str):
                    try:
                        logging.info(f"Downloading image from image_url: {output['image_url']}")
                        # Download the image from the URL
                        response = requests.get(output["image_url"], timeout=30)
                        response.raise_for_status()
                        image_data = response.content
                        logging.info("Successfully downloaded edited image from Qwen API image_url")
                    except Exception as e:
                        logging.error(f"Failed to download image from image_url: {e}")
                        self.error_occurred.emit(f"Failed to download edited image: {e}")
                        return
                
                # Fallback: try base64 image data if present
                elif "image" in output and isinstance(output["image"], str):
                    try:
                        # Remove the data:image/png;base64, prefix if present
                        image_string = output["image"]
                        if image_string.startswith("data:image/"):
                            image_string = image_string.split(",", 1)[1]
                        
                        image_data = base64.b64decode(image_string)
                        logging.info("Successfully decoded Qwen API image response")
                    except Exception as e:
                        logging.error(f"Failed to decode Qwen API image: {e}")
                
                # Additional fallback: check for direct image data
                elif "image_data" in output:
                    try:
                        image_data = base64.b64decode(output["image_data"])
                        logging.info("Successfully decoded image_data from Qwen API")
                    except Exception as e:
                        logging.error(f"Failed to decode image_data: {e}")
            
            if not image_data:
                logging.error(f"No valid image data found. Available keys: {list(output.keys()) if isinstance(output, dict) else 'Not a dict'}")
                self.error_occurred.emit(f"No valid image data found in Qwen API response. Response: {result}")
                return
            
            # Convert to PIL Image
            try:
                image = Image.open(io.BytesIO(image_data))
                logging.info("Edited image successfully retrieved from Sever")
            except Exception as e:
                self.error_occurred.emit(f"Failed to create image from data: {e}")
                return

            if self._is_running:
                metadata = {
                    "mode": "image_editing",
                    "prompt": self.prompt,
                    "negative_prompt": self.negative_prompt,
                    "input_image": self.image_path,
                    "seed": self.seed,
                    "output_format": self.output_format,
                    "size": self.size,
                    "enable_safety_checker": self.enable_safety_checker,
                    "true_cfg_scale": self.true_cfg_scale,
                    "num_inference_steps": self.num_inference_steps,
                    "runpod_endpoint": self.client.endpoint_url,
                }
                self.result_ready.emit(image, metadata)
                self.progress_updated.emit(100)

        except Exception as e:
            import traceback
            err = f"{e}\n\n" + traceback.format_exc()
            logging.error(f"Image editing error: {e}")
            self.error_occurred.emit(err)

    def stop(self) -> None:
        self._is_running = False
        self.quit()
        self.wait()


class QwenImageGenerator(QThread):
    """Thread for running image generation in the background"""
    result_ready = Signal(bytes, dict)  # image_data, metadata
    progress_updated = Signal(int)
    error_occurred = Signal(str)
    finished = Signal()
    
    def __init__(self, client, prompt: str, negative_prompt: str,
                 size: str = "1024*1024", seed: int = -1, enable_safety_checker: bool = True,
                 true_cfg_scale: float = 4.0, num_inference_steps: int = 50):
        super().__init__()
        self.client = client
        self.prompt = prompt
        self.negative_prompt = negative_prompt
        self.size = size
        self.seed = seed
        self.enable_safety_checker = enable_safety_checker
        self.true_cfg_scale = true_cfg_scale
        self.num_inference_steps = num_inference_steps
        self._is_running = False
    
    def run(self):
        try:
            self._is_running = True
            logging.info("QwenImageGenerator: starting image generation")
            
            self.progress_updated.emit(10)
            
            # Submit generation job
            logging.info("Submitting image generation job to Sever...")
            result = self.client.generate_image(
                prompt=self.prompt,
                negative_prompt=self.negative_prompt,
                size=self.size,
                seed=self.seed,
                enable_safety_checker=self.enable_safety_checker,
                true_cfg_scale=self.true_cfg_scale,
                num_inference_steps=self.num_inference_steps
            )
            
            self.progress_updated.emit(30)
            
            if not self._is_running:
                return
            
            # Gateway returns the final result directly (no polling needed)
            logging.info(f"Gateway returned result: {result}")
            
            self.progress_updated.emit(50)
            
            if not self._is_running:
                return
            
            # Check if we have the final result directly
            if "output" in result:
                # Direct result from gateway
                output = result["output"]
                logging.info("Received direct result from gateway")
            elif "id" in result:
                # Still using job-based workflow, poll for completion
                job_id = result["id"]
                logging.info(f"Generation job submitted with ID: {job_id}")
                self.progress_updated.emit(70)
                final_result = self.client._poll_generation_job(job_id)
                if "output" not in final_result:
                    raise Exception("No output in final result")
                output = final_result["output"]
            else:
                raise Exception("No output or job ID returned from gateway")
            
            self.progress_updated.emit(80)
            image_data = None
            
            # Handle different output formats
            if isinstance(output, dict):
                if "result" in output and isinstance(output["result"], str):
                    # Download image from URL
                    try:
                        logging.info(f"Downloading generated image from: {output['result']}")
                        response = requests.get(output["result"], timeout=30)
                        response.raise_for_status()
                        image_data = response.content
                        logging.info("Successfully downloaded generated image")
                    except Exception as e:
                        raise Exception(f"Failed to download generated image: {e}")
                
                elif "image" in output and isinstance(output["image"], str):
                    # Handle base64 image data
                    try:
                        image_string = output["image"]
                        if image_string.startswith("data:image/"):
                            image_string = image_string.split(",", 1)[1]
                        image_data = base64.b64decode(image_string)
                        logging.info("Successfully decoded base64 image data")
                    except Exception as e:
                        raise Exception(f"Failed to decode base64 image: {e}")
            
            if not image_data:
                raise Exception("No valid image data found in generation result")
            
            # Create metadata
            metadata = {
                "mode": "image_generation",
                "prompt": self.prompt,
                "negative_prompt": self.negative_prompt,
                "size": self.size,
                "seed": self.seed,
                "enable_safety_checker": self.enable_safety_checker,
                "true_cfg_scale": self.true_cfg_scale,
                "num_inference_steps": self.num_inference_steps,
                "runpod_endpoint": self.client.endpoint_url,
            }
            
            if self._is_running:
                self.result_ready.emit(image_data, metadata)
                self.progress_updated.emit(100)
                logging.info("Image generation completed successfully")
        
        except Exception as e:
            if self._is_running:
                logging.error(f"Image generation error: {e}")
                self.error_occurred.emit(str(e))
        finally:
            self._is_running = False
            self.finished.emit()
    
    def stop(self):
        self._is_running = False
        self.quit()
        self.wait()





from PySide2.QtCore import QPropertyAnimation, QAbstractAnimation
from PySide2.QtWidgets import QToolButton, QSizePolicy

class AudioRecorderWidget(QWidget):
    """Widget for recording audio and converting to text"""
    # Signals to marshal work back to the UI thread
    transcription_ready = Signal(str)
    status_changed = Signal(str)
    
    def __init__(self, target_text_edit, parent=None):
        super().__init__(parent)
        self.target_text_edit = target_text_edit
        self.is_recording = False
        self.audio_data = None
        self.recorder = None
        self.recognizer = None
        
        self.setup_ui()
        # Wire signals
        self.transcription_ready.connect(self._apply_transcription)
        self.status_changed.connect(self.status_label.setText)
        if AUDIO_RECORDING_AVAILABLE:
            self.setup_audio()
        else:
            self.setup_ui_no_audio()
    
    def setup_ui(self):
        """Create the audio recording UI"""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Record button
        self.record_btn = QPushButton("🎤 Record")
        self.record_btn.clicked.connect(self.toggle_recording)
        self.record_btn.setToolTip("Start recording audio from your microphone. The audio will be automatically converted to text and inserted into the prompt field.")
        self.record_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                border: none;
                padding: 6px 12px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
            QPushButton:pressed {
                background-color: #bd2130;
            }
        """)
        
        # Stop button (initially hidden)
        self.stop_btn = QPushButton("⏹️ Stop")
        self.stop_btn.clicked.connect(self.stop_recording)
        self.stop_btn.setVisible(False)
        self.stop_btn.setToolTip("Stop recording audio and process the recorded audio into text.")
        self.stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                border: none;
                padding: 6px 12px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)
        
        # Status label
        self.status_label = QLabel("Ready to record")
        self.status_label.setStyleSheet("color: #17a2b8; font-size: 12px;")
        
        layout.addWidget(self.record_btn)
        layout.addWidget(self.stop_btn)
        layout.addWidget(self.status_label)
        layout.addStretch()
    
    def setup_ui_no_audio(self):
        """Setup UI when audio dependencies are not available"""
        self.record_btn.setEnabled(False)
        self.status_label.setText("Audio recording not available - install dependencies")
        self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
    
    def setup_audio(self):
        """Initialize audio recording components"""
        try:
            self.recognizer = sr.Recognizer()
            self.audio = pyaudio.PyAudio()
            self.recorder = None
            
            # Check if audio devices are available
            self._check_audio_devices()
            
        except Exception as e:
            print(f"Audio setup failed: {e}")
            self.record_btn.setEnabled(False)
            self.status_label.setText(f"Audio setup failed: {str(e)}")
            self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
    
    def _check_audio_devices(self):
        """Check if audio input devices are available"""
        try:
            if not hasattr(self, 'audio') or not self.audio:
                raise Exception("Audio system not initialized")
            
            # Get device count
            device_count = self.audio.get_device_count()
            if device_count == 0:
                raise Exception("No audio devices found")
            
            # Check for input devices
            input_devices = []
            for i in range(device_count):
                try:
                    device_info = self.audio.get_device_info_by_index(i)
                    if device_info['maxInputChannels'] > 0:
                        input_devices.append(device_info)
                except Exception:
                    continue
            
            if not input_devices:
                raise Exception("No audio input devices found")
            
            # Test if we can open an audio stream
            try:
                test_stream = self.audio.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=44100,
                    input=True,
                    frames_per_buffer=1024
                )
                test_stream.close()
            except Exception as e:
                raise Exception(f"Cannot access audio input: {str(e)}")
            
            # Set default input device
            self.default_input_device = input_devices[0]['index']
            self.status_label.setText("Audio recording ready")
            self.status_label.setStyleSheet("color: #28a745; font-size: 12px;")
            
        except Exception as e:
            print(f"Audio device check failed: {e}")
            self.record_btn.setEnabled(False)
            self.status_label.setText(f"No recording device: {str(e)}")
            self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
            # Set a flag to prevent recording attempts
            self.audio_devices_available = False
    
    def check_audio_device_availability(self):
        """Check if audio devices are still available (can be called periodically)"""
        try:
            if not hasattr(self, 'audio') or not self.audio:
                return False
            
            # Quick check if we can still access audio devices
            device_count = self.audio.get_device_count()
            if device_count == 0:
                return False
            
            # Check if any input devices are still available
            for i in range(device_count):
                try:
                    device_info = self.audio.get_device_info_by_index(i)
                    if device_info['maxInputChannels'] > 0:
                        return True
                except Exception:
                    continue
            
            return False
            
        except Exception as e:
            print(f"Error checking audio device availability: {e}")
            return False
    
    def toggle_recording(self):
        """Start or stop recording"""
        if not self.is_recording:
            # Check if audio devices are still available before starting
            if hasattr(self, 'audio_devices_available') and not self.audio_devices_available:
                self.status_label.setText("No recording device available")
                self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
                return
            
            # Additional check for device availability
            if not self.check_audio_device_availability():
                self.status_label.setText("Recording device disconnected")
                self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
                self.record_btn.setEnabled(False)
                return
            
            self.start_recording()
        else:
            self.stop_recording()
    
    def start_recording(self):
        """Start audio recording"""
        if not AUDIO_RECORDING_AVAILABLE:
            self.status_label.setText("Audio recording not available")
            self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
            return
        
        # Check if audio devices are available
        if hasattr(self, 'audio_devices_available') and not self.audio_devices_available:
            self.status_label.setText("No recording device available")
            self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
            return
            
        try:
            # Verify audio system is still working
            if not hasattr(self, 'audio') or not self.audio:
                raise Exception("Audio system not initialized")
            
            self.is_recording = True
            self.audio_data = []
            
            # Audio settings
            CHUNK = 1024
            FORMAT = pyaudio.paInt16
            CHANNELS = 1
            RATE = 44100
            
            # Try to open audio stream with error handling
            try:
                self.recorder = self.audio.open(
                    format=FORMAT,
                    channels=CHANNELS,
                    rate=RATE,
                    input=True,
                    frames_per_buffer=CHUNK,
                    input_device_index=getattr(self, 'default_input_device', None)
                )
            except Exception as stream_error:
                # Try without specifying device index
                try:
                    self.recorder = self.audio.open(
                        format=FORMAT,
                        channels=CHANNELS,
                        rate=RATE,
                        input=True,
                        frames_per_buffer=CHUNK
                    )
                except Exception as fallback_error:
                    raise Exception(f"Cannot open audio stream: {str(stream_error)}. Fallback failed: {str(fallback_error)}")
            
            # Test if the stream is actually working
            try:
                test_data = self.recorder.read(1024, exception_on_overflow=False)
                if not test_data:
                    raise Exception("Audio stream not receiving data")
            except Exception as test_error:
                self.recorder.close()
                raise Exception(f"Audio stream test failed: {str(test_error)}")
            
            # Update UI
            self.record_btn.setVisible(False)
            self.stop_btn.setVisible(True)
            self.status_label.setText("🔴 Recording...")
            self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
            
            # Start recording in a separate thread
            self.recording_thread = threading.Thread(target=self._record_audio)
            self.recording_thread.daemon = True
            self.recording_thread.start()
            
        except Exception as e:
            print(f"Failed to start recording: {e}")
            self.status_label.setText(f"Recording failed: {str(e)}")
            self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
            self.is_recording = False
            
            # Reset UI state
            self.record_btn.setVisible(True)
            self.stop_btn.setVisible(False)
            
            # Show user-friendly error message
            error_msg = str(e).lower()
            if "no input devices" in error_msg or "no audio devices" in error_msg:
                self.status_label.setText("No microphone or recording device found")
            elif "cannot access audio input" in error_msg or "audio stream" in error_msg:
                self.status_label.setText("Cannot access microphone - check permissions")
            elif "busy" in error_msg or "already" in error_msg:
                self.status_label.setText("Audio device is busy - try again")
            else:
                self.status_label.setText(f"Recording error: {str(e)}")
    
    def _record_audio(self):
        """Record audio in a separate thread"""
        try:
            # Check if recorder is valid before starting the loop
            if not hasattr(self, 'recorder') or not self.recorder:
                print("Error: No audio recorder available")
                self.is_recording = False
                self.status_changed.emit("No audio recorder available")
                return
                
            while self.is_recording:
                try:
                    # Check if recorder is still valid
                    if not hasattr(self, 'recorder') or not self.recorder:
                        print("Audio recorder became unavailable during recording")
                        break
                        
                    data = self.recorder.read(1024, exception_on_overflow=False)
                    if data:
                        self.audio_data.append(data)
                    else:
                        # No data received, might indicate device disconnected
                        print("Warning: No audio data received")
                        break
                except Exception as read_error:
                    print(f"Error reading audio data: {read_error}")
                    # Check if it's a device disconnection or invalid device
                    error_msg = str(read_error).lower()
                    if "input overflowed" in error_msg:
                        print("Audio input overflowed - continuing...")
                        continue
                    elif "invalid device" in error_msg or "no input devices" in error_msg or "device not available" in error_msg:
                        print("Audio device became unavailable - stopping recording")
                        break
                    else:
                        # For other errors, try to continue but limit retries
                        if not hasattr(self, '_read_error_count'):
                            self._read_error_count = 0
                        self._read_error_count += 1
                        if self._read_error_count > 5:  # Stop after 5 consecutive errors
                            print("Too many consecutive read errors - stopping recording")
                            break
                        continue
        except Exception as e:
            print(f"Recording error: {e}")
            # Signal the main thread that recording failed
            self.is_recording = False
            # Update UI from the recording thread
            try:
                self.status_changed.emit(f"Recording failed: {str(e)}")
            except Exception:
                pass
        finally:
            # Ensure is_recording is set to False when thread exits
            self.is_recording = False
    
    def stop_recording(self):
        """Stop audio recording and automatically convert to text"""
        try:
            self.is_recording = False
            
            # Safely stop and close the recorder
            if hasattr(self, 'recorder') and self.recorder:
                try:
                    if self.recorder.is_active():
                        self.recorder.stop_stream()
                    self.recorder.close()
                except Exception as close_error:
                    print(f"Error closing audio stream: {close_error}")
                finally:
                    self.recorder = None
            
            # Ensure the recording thread has finished
            if hasattr(self, 'recording_thread') and self.recording_thread and self.recording_thread.is_alive():
                try:
                    # Give the thread more time to finish gracefully
                    self.recording_thread.join(timeout=2.0)
                    if self.recording_thread.is_alive():
                        print("Warning: Recording thread did not stop gracefully")
                        # Force cleanup - the thread should exit due to is_recording = False
                        # but if it doesn't, we'll let it run as daemon thread
                except Exception as thread_error:
                    print(f"Error joining recording thread: {thread_error}")
                finally:
                    # Clean up the thread reference
                    self.recording_thread = None
            
            # Update UI
            self.record_btn.setVisible(True)
            self.stop_btn.setVisible(False)
            
            # Check if we have any audio data to convert
            if hasattr(self, 'audio_data') and self.audio_data and len(self.audio_data) > 0:
                self.status_changed.emit("🔄 Converting to text...")
                
                # Automatically convert to text in a separate thread to avoid UI freezing
                self.conversion_thread = threading.Thread(target=self._auto_convert_to_text)
                self.conversion_thread.daemon = True
                self.conversion_thread.start()
            else:
                self.status_changed.emit("No audio data recorded")
                print("Warning: No audio data was recorded")
            
        except Exception as e:
            print(f"Failed to stop recording: {e}")
            self.status_label.setText(f"Stop failed: {e}")
            self.status_label.setStyleSheet("color: #dc3545; font-size: 12px;")
            
            # Ensure UI is reset even if there's an error
            try:
                self.record_btn.setVisible(True)
                self.stop_btn.setVisible(False)
            except Exception:
                pass
    
    def _auto_convert_to_text(self):
        """Automatically convert recorded audio to text (runs in separate thread)"""
        if not AUDIO_RECORDING_AVAILABLE:
            self.status_changed.emit("Audio recording not available")
            return
            
        try:
            if not self.audio_data:
                self.status_changed.emit("No audio data to convert")
                return
            
            # Convert audio data to WAV format
            wav_data = b''.join(self.audio_data)
            
            # Use speech recognition
            audio_source = sr.AudioData(wav_data, 44100, 2)
            # Guard: recognizer should exist
            if not self.recognizer:
                self.status_changed.emit("Speech recognizer unavailable")
                return
            text = self.recognizer.recognize_google(audio_source)
            
            # Insert text into target field
            if text:
                self.transcription_ready.emit(text)
                self.status_changed.emit("✅ Text converted successfully")
            else:
                self.status_changed.emit("No speech detected")
                
        except sr.UnknownValueError:
            self.status_changed.emit("Could not understand audio")
        except sr.RequestError as e:
            self.status_changed.emit(f"Speech service error: {e}")
        except Exception as e:
            print(f"Text conversion failed: {e}")
            self.status_changed.emit(f"Conversion failed: {e}")

    def _apply_transcription(self, text: str) -> None:
        """Apply transcribed text to the target field on the UI thread."""
        try:
            # Clear previous text and set the new transcribed text
            self.target_text_edit.setPlainText(text)
        except Exception as e:
            self.status_changed.emit(f"Apply text failed: {e}")
    
    def convert_to_text(self):
        """Convert recorded audio to text using speech recognition (legacy method)"""
        if not AUDIO_RECORDING_AVAILABLE:
            self.status_label.setText("Audio recording not available")
            return
            
        try:
            if not self.audio_data:
                self.status_label.setText("No audio data to convert")
                return
            
            self.status_label.setText("🔄 Converting to text...")
            
            # Convert audio data to WAV format
            wav_data = b''.join(self.audio_data)
            
            # Use speech recognition
            audio_source = sr.AudioData(wav_data, 44100, 2)
            text = self.recognizer.recognize_google(audio_source)
            
            # Insert text into target field
            if text:
                current_text = self.target_text_edit.toPlainText()
                if current_text:
                    self.target_text_edit.setPlainText(current_text + " " + text)
                else:
                    self.target_text_edit.setPlainText(text)
                
                self.status_label.setText("✅ Text converted successfully")
            else:
                self.status_label.setText("No speech detected")
                
        except sr.UnknownValueError:
            self.status_label.setText("Could not understand audio")
        except sr.RequestError as e:
            self.status_label.setText(f"Speech service error: {e}")
        except Exception as e:
            print(f"Text conversion failed: {e}")
            self.status_label.setText(f"Conversion failed: {e}")
    
    def cleanup(self):
        """Clean up audio resources"""
        if self.recorder:
            self.recorder.stop_stream()
            self.recorder.close()
        if hasattr(self, 'audio'):
            self.audio.terminate()


class CollapsibleBox(QWidget):
    def __init__(self, title="", parent=None, hide_widget=None):
        super().__init__(parent)
        
        # Store reference to widget to hide when expanded
        self.hide_widget = hide_widget

        self.toggle_button = QToolButton(text=title, checkable=True, checked=True)
        self.toggle_button.setStyleSheet("""
            QToolButton { 
                border: 2px solid #404040; 
                font-weight: bold; 
                color: #ffffff; 
                text-align: left;
                background-color: #2d2d2d;
                border-radius: 8px;
                padding: 8px;
            } 
            QToolButton:checked { 
                color: #0078d4; 
            }
        """)
        self.toggle_button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.toggle_button.setArrowType(Qt.DownArrow)
        self.toggle_button.pressed.connect(self.on_pressed)

        self.content_area = QWidget()
        self.content_area.setVisible(True)  # Start visible
        self.content_area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        lay = QVBoxLayout(self)
        lay.setSpacing(0)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.toggle_button)
        lay.addWidget(self.content_area)
        
        # Initialize: hide the image settings group if provided (since we start expanded)
        if self.hide_widget:
            self.hide_widget.setVisible(False)

    def on_pressed(self):
        # Toggle the checked state
        self.toggle_button.setChecked(not self.toggle_button.isChecked())
        
        # Get the new state after toggle
        is_expanded = self.toggle_button.isChecked()
        
        # Update arrow based on new state
        self.toggle_button.setArrowType(Qt.DownArrow if is_expanded else Qt.RightArrow)

        # Show/hide the content area
        if is_expanded:
            # Expanding: show content and hide the image settings group
            print("Expanding CollapsibleBox")
            self.content_area.setVisible(True)
            # Show all child widgets
            for child in self.content_area.findChildren(QWidget):
                child.setVisible(True)
            # Hide the image settings group if provided
            if self.hide_widget:
                self.hide_widget.setVisible(False)
        else:
            # Collapsing: hide content and show the image settings group
            print("Collapsing CollapsibleBox")
            # Hide all child widgets
            for child in self.content_area.findChildren(QWidget):
                child.setVisible(False)
            self.content_area.setVisible(False)
            # Show the image settings group if provided
            if self.hide_widget:
                self.hide_widget.setVisible(True)


    def setContentLayout(self, layout):
        self.content_area.setLayout(layout)


class SecureApiKeyStorage:
    """Secure storage for API keys and working gateway endpoints using encryption"""
    
    def __init__(self, filename="secure_api_key.dat"):
        self.filename = filename
        self.salt_file = "api_key_salt.dat"
        
    def _get_key(self) -> bytes:
        """Generate encryption key from machine-specific data"""
        import hashlib
        import platform
        
        # Create a machine-specific identifier
        machine_id = f"{platform.node()}{platform.system()}{platform.processor()}"
        return hashlib.pbkdf2_hmac('sha256', machine_id.encode(), b'visionforge_salt', 100000)
    
    def save_api_key(self, api_key: str, working_endpoint: str = None) -> bool:
        """Save API key and working gateway endpoint securely"""
        try:
            from cryptography.fernet import Fernet
            import base64
            import json
            
            # Generate encryption key
            key = base64.urlsafe_b64encode(self._get_key())
            fernet = Fernet(key)
            
            # Create data structure with both API key and endpoint
            data = {
                "api_key": api_key,
                "working_endpoint": working_endpoint or "",
                "timestamp": __import__('time').time()
            }
            
            # Encrypt the data
            encrypted_data = fernet.encrypt(json.dumps(data).encode())
            
            # Save encrypted data and salt
            with open(self.filename, 'wb') as f:
                f.write(encrypted_data)
            
            # Save salt for verification
            with open(self.salt_file, 'wb') as f:
                f.write(b'visionforge_salt')
            
            return True
        except Exception as e:
            print(f"Failed to save API key and endpoint: {e}")
            return False
    
    def load_api_key(self) -> str:
        """Load API key securely (backward compatibility)"""
        data = self.load_api_data()
        return data.get("api_key", "") if data else ""
    
    def load_api_data(self) -> dict:
        """Load API key and working endpoint data securely"""
        try:
            from cryptography.fernet import Fernet
            import base64
            import json
            
            if not os.path.exists(self.filename):
                logging.debug("API data file does not exist")
                return {}
            
            # Check file size
            file_size = os.path.getsize(self.filename)
            if file_size == 0:
                logging.debug("API data file is empty")
                return {}
            
            # Generate encryption key
            key = base64.urlsafe_b64encode(self._get_key())
            fernet = Fernet(key)
            
            # Load and decrypt the data
            with open(self.filename, 'rb') as f:
                encrypted_data = f.read()
            
            if not encrypted_data:
                logging.debug("No encrypted data found in file")
                return {}
            
            decrypted_data = fernet.decrypt(encrypted_data)
            if not decrypted_data:
                logging.debug("Failed to decrypt data")
                return {}
            
            data = json.loads(decrypted_data.decode())
            
            # Handle backward compatibility for old format (just API key)
            if isinstance(data, str):
                return {"api_key": data, "working_endpoint": ""}
            
            return data
            
        except json.JSONDecodeError as e:
            logging.debug(f"JSON decode error in API data: {e}")
            return {}
        except Exception as e:
            logging.debug(f"Failed to load API data: {e}")
            return {}
    
    def load_working_endpoint(self) -> str:
        """Load working gateway endpoint"""
        data = self.load_api_data()
        return data.get("working_endpoint", "") if data else ""
    
    def clear_api_key(self) -> bool:
        """Clear stored API key"""
        try:
            if os.path.exists(self.filename):
                os.remove(self.filename)
            if os.path.exists(self.salt_file):
                os.remove(self.salt_file)
            return True
        except Exception as e:
            print(f"Failed to clear API key: {e}")
            return False

class CreditPurchaseDialog(QDialog):
    """Dialog for purchasing credits with institutional payment options"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("💳 Purchase Credits")
        self.setModal(True)
        self.setFixedSize(900, 800)
        # Apply dialog base theme according to app theme
        self.is_dark = bool(getattr(parent, 'is_dark_theme', True))
        dialog_css_dark = """
            QDialog { background-color: #1e1e1e; border: 2px solid #404040; border-radius: 12px; color: #ffffff; }
            QLabel { color: #ffffff; }
            QGroupBox { color: #ffffff; border: 2px solid #4a4a4a; border-radius: 12px; background-color: #2a2a2a; }
            QRadioButton, QCheckBox { color: #ffffff; }
            QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox { background-color: #2a2a2a; color: #ffffff; border: 1px solid #4a4a4a; border-radius: 8px; }
            QPushButton { color: #ffffff; }
        """
        dialog_css_light = """
            QDialog { background-color: #ffffff; border: 2px solid #e1e5e9; border-radius: 12px; color: #000000; }
            QLabel { color: #000000; }
            QGroupBox { color: #1a1a1a; border: 3px solid #667eea; border-radius: 15px; background-color: #f8f9fa; }
            QRadioButton, QCheckBox { color: #000000; }
            QLineEdit, QTextEdit, QSpinBox, QDoubleSpinBox, QComboBox { background-color: #ffffff; color: #000000; border: 1px solid #e1e5e9; border-radius: 8px; }
            QPushButton { color: #000000; }
        """
        self.setStyleSheet(dialog_css_dark if self.is_dark else dialog_css_light)
        
        # Credit packages - Original 6-tier system with real Stripe Price IDs
        self.credit_packages =         self.credit_packages = [
            {"credits": 25, "price": 10.00, "label": "Starter", "description": "Great for quick tests and light use.", "stripe_price_id": "price_1S8FvSPIviS0V9FZy5H4ZKlG"},
            {"credits": 50, "price": 18.00, "label": "Creator", "description": "More credits for regular projects.", "stripe_price_id": "price_1S8Fw2PIviS0V9FZaXHXo4dg"},
            {"credits": 100, "price": 30.00, "label": "Pro", "description": "Best value for serious creators.", "stripe_price_id":  "price_1S8FwPPIviS0V9FZQ17U9jHO"},
            {"credits": 200, "price": 55.00, "label": "Enterprise", "description": "High-volume plan for teams.", "stripe_price_id": "price_1S8FwwPIviS0V9FZ3Zai4sF7"},
        
        ]

        # Optional JSON override for packages
        self.credit_packages = self._load_credit_packages_override(self.credit_packages)
        
        self.selected_package = None
        self.setup_ui()
            
    def _load_credit_packages_override(self, default_packages: list) -> list:
        """Load credit packages from JSON override if present.
        Search order:
          1) Same directory as the executable (frozen bundle)
          2) AppData/Roaming/VisionForge/credit_packages.json on Windows
          3) Current working directory
        File format: array of objects with keys: label, credits, price, stripe_price_id, description (optional)
        """
        try:
            import json, sys
            from pathlib import Path

            def is_valid(pkg: dict) -> bool:
                required = ["label", "credits", "price", "stripe_price_id"]
                return all(k in pkg for k in required) and isinstance(pkg["credits"], (int, float)) and isinstance(pkg["price"], (int, float))

            candidates: list[Path] = []
            if getattr(sys, 'frozen', False):
                exe_dir = Path(sys.executable).parent
                candidates.append(exe_dir / 'credit_packages.json')
            else:
                here = Path(__file__).parent
                candidates.append(here / 'credit_packages.json')

            try:
                appdata = os.getenv('APPDATA')
                if appdata:
                    candidates.append(Path(appdata) / 'VisionForge' / 'credit_packages.json')
            except Exception:
                pass

            candidates.append(Path.cwd() / 'credit_packages.json')

            for path in candidates:
                try:
                    if path.exists():
                        with open(path, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        if isinstance(data, list):
                            filtered = [pkg for pkg in data if isinstance(pkg, dict) and is_valid(pkg)]
                            if filtered:
                                return filtered
                except Exception as e:
                    print(f"Failed to load credit_packages override from {path}: {e}")
            return default_packages
        except Exception as e:
            print(f"Package override error: {e}")
            return default_packages

    def setup_ui(self):
        # --- Scrollable container ---
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(25)
        layout.setContentsMargins(40, 40, 40, 40)

        # Header
        header = QLabel("💳 Purchase Credits")
        header_css_dark = """
            font-size: 16px; font-weight: bold; margin-bottom: 15px; padding: 20px; background-color: #333333; color: #ffffff; border-radius: 12px;
        """
        header_css_light = """
            font-size: 16px; font-weight: bold; margin-bottom: 15px; padding: 20px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #667eea, stop:1 #764ba2); color: white; border-radius: 12px;
        """
        header.setStyleSheet(header_css_dark if self.is_dark else header_css_light)
        header.setAlignment(Qt.AlignCenter)
        layout.addWidget(header)

        # Description
        desc = QLabel("Choose a credit package that fits your needs. Credits are used for both image generation and editing.\nEach credit allows you to generate or edit one image.")
        desc.setWordWrap(True)
        desc_css_dark = """
            font-size: 12px; color: #e6e6e6; margin-bottom: 25px; padding: 20px; background-color: #2a2a2a; border-radius: 10px; border: 2px solid #3a3a3a; line-height: 1.5;
        """
        desc_css_light = """
            font-size: 12px; color: #2c3e50; margin-bottom: 25px; padding: 20px; background-color: #f8f9fa; border-radius: 10px; border: 2px solid #e9ecef; line-height: 1.5;
        """
        desc.setStyleSheet(desc_css_dark if self.is_dark else desc_css_light)
        desc.setAlignment(Qt.AlignCenter)
        layout.addWidget(desc)

        # Credit packages
        packages_group = QGroupBox("📦 Credit Packages")
        packages_css_dark = """
            QGroupBox { font-size: 14px; font-weight: bold; color: #ffffff; border: 2px solid #4a4a4a; border-radius: 12px; margin-top: 15px; padding-top: 20px; background-color: #2a2a2a; }
            QGroupBox::title { subcontrol-origin: margin; left: 20px; padding: 0 15px; background-color: #2a2a2a; color: #ffffff; }
        """
        packages_css_light = """
            QGroupBox { font-size: 14px; font-weight: bold; color: #1a1a1a; border: 3px solid #667eea; border-radius: 15px; margin-top: 15px; padding-top: 20px; background-color: #f8f9fa; }
            QGroupBox::title { subcontrol-origin: margin; left: 20px; padding: 0 15px; background-color: #f8f9fa; color: #1a1a1a; }
        """
        packages_group.setStyleSheet(packages_css_dark if self.is_dark else packages_css_light)
        packages_layout = QGridLayout()
        packages_layout.setSpacing(20)
        packages_layout.setContentsMargins(20, 20, 20, 20)

        self.package_buttons = []
        self.package_button_group = QButtonGroup()  # Add button group for single selection
        
        for i, package in enumerate(self.credit_packages):
            base_price = package['credits'] * 0.5
            savings = max(0, base_price - package['price'])
            savings_percent = int((savings / base_price) * 100) if base_price > 0 else 0

            btn = QPushButton()
            btn.setCheckable(True)
            
            # Create a closure to capture the package correctly
            def make_click_handler(pkg):
                # Accepts both clicked() and clicked(bool) signal overloads
                return lambda checked=False: self.select_package(pkg)
            
            btn.clicked.connect(make_click_handler(package))
            
            # Add to button group to ensure only one can be selected
            self.package_button_group.addButton(btn, i)
            btn.setText(f"{package['label']}\n${package['price']:.2f}\n{package['credits']} Credits\n${package['price']/package['credits']:.3f} per credit")
            btn_css_dark = """
                QPushButton { padding: 20px; font-size: 12px; font-weight: bold; border: 2px solid #4a4a4a; border-radius: 12px; background-color: #333333; min-height: 140px; min-width: 180px; text-align: center; color: #ffffff; }
                QPushButton:checked { border-color: #667eea; background-color: #3a3f55; color: #ffffff; }
                QPushButton:hover { background-color: #3a3a3a; border-color: #667eea; }
            """
            btn_css_light = """
                QPushButton { padding: 20px; font-size: 12px; font-weight: bold; border: 3px solid #e1e5e9; border-radius: 15px; background-color: #ffffff; min-height: 140px; min-width: 180px; text-align: center; color: #1a1a1a; }
                QPushButton:checked { border-color: #667eea; background-color: #e8f2ff; color: #1a1a1a; }
                QPushButton:hover { background-color: #f8f9fa; border-color: #667eea; }
            """
            btn.setStyleSheet(btn_css_dark if self.is_dark else btn_css_light)
            packages_layout.addWidget(btn, i // 3, i % 3)
            self.package_buttons.append(btn)

        packages_group.setLayout(packages_layout)
        layout.addWidget(packages_group)

        # Payment methods
        payment_group = QGroupBox("💳 Payment Methods")
        payment_group.setStyleSheet(packages_group.styleSheet())
        payment_layout = QVBoxLayout()
        payment_layout.setSpacing(15)
        payment_layout.setContentsMargins(20, 20, 20, 20)

        self.payment_methods = QButtonGroup()
        self.payment_methods.setExclusive(True)  # Ensure only one can be selected
        payment_options = [
            ("💳 Credit Card (Stripe)", "Secure payment processing with industry-standard encryption", True),
            ("🅿️ PayPal (Coming soon)", "PayPal checkout will be available soon", False),
            ("🏦 Bank Transfer (Institutional)", "For large organizations - contact for pricing", False),
            ("📄 Invoice (Enterprise)", "Billing for enterprise customers - net 30 terms", False)
        ]

        for text, description, is_default in payment_options:
            option_widget = QWidget()
            option_css_dark = """
                QWidget { background-color: #2a2a2a; border: 2px solid #3a3a3a; border-radius: 10px; padding: 15px; }
                QWidget:hover { border-color: #667eea; background-color: #333333; }
            """
            option_css_light = """
                QWidget { background-color: #ffffff; border: 2px solid #e1e5e9; border-radius: 10px; padding: 15px; }
                QWidget:hover { border-color: #667eea; background-color: #f8f9fa; }
            """
            option_widget.setStyleSheet(option_css_dark if self.is_dark else option_css_light)
            option_layout = QHBoxLayout(option_widget)
            option_layout.setSpacing(15)

            radio_btn = QRadioButton(text)
            radio_btn.setChecked(is_default)
            radio_css_dark = """
                QRadioButton { font-size: 12px; font-weight: bold; color: #ffffff; }
                QRadioButton::indicator { width: 20px; height: 20px; }
                QRadioButton::indicator::unchecked { border: 3px solid #5a5a5a; border-radius: 10px; background-color: #2a2a2a; }
                QRadioButton::indicator::checked { border: 3px solid #667eea; border-radius: 10px; background-color: #667eea; }
            """
            radio_css_light = """
                QRadioButton { font-size: 12px; font-weight: bold; color: #1a1a1a; }
                QRadioButton::indicator { width: 20px; height: 20px; }
                QRadioButton::indicator::unchecked { border: 3px solid #bdc3c7; border-radius: 10px; background-color: white; }
                QRadioButton::indicator::checked { border: 3px solid #667eea; border-radius: 10px; background-color: #667eea; }
            """
            radio_btn.setStyleSheet(radio_css_dark if self.is_dark else radio_css_light)
            
            # Connect the radio button click event
            radio_btn.clicked.connect(self.on_payment_method_selected)

            desc_label = QLabel(description)
            desc_label.setStyleSheet(("color: #d0d0d0;" if self.is_dark else "color: #2c3e50;") + " font-size: 12px; line-height: 1.4;")
            desc_label.setWordWrap(True)

            option_layout.addWidget(radio_btn)
            option_layout.addWidget(desc_label)
            option_layout.addStretch()

            payment_layout.addWidget(option_widget)
            self.payment_methods.addButton(radio_btn, len(self.payment_methods.buttons()))

        payment_group.setLayout(payment_layout)
        layout.addWidget(payment_group)

        # Package info
        self.package_info = QLabel("Select a package to see details")
        self.package_info.setStyleSheet((
            "padding: 25px; background-color: #2a2a2a; border-radius: 15px; margin: 15px; border: 2px solid #3a3a3a; font-size: 14px; font-weight: bold; color: #ffffff; text-align: center;"
            if self.is_dark else
            "padding: 25px; background-color: #ffffff; border-radius: 15px; margin: 15px; border: 3px solid #e1e5e9; font-size: 14px; font-weight: bold; color: #1a1a1a; text-align: center;"
        ))
        self.package_info.setWordWrap(True)
        self.package_info.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.package_info)

        # --- Scroll wrapper ---
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(container)

        # --- Final layout with fixed buttons ---
        main_layout = QVBoxLayout(self)
        main_layout.addWidget(scroll)

        button_layout = QHBoxLayout()
        button_layout.setSpacing(20)
        button_layout.setContentsMargins(20, 20, 20, 20)

        cancel_btn = QPushButton("❌ Cancel")
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setToolTip("Cancel the credit purchase and close this dialog.")
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                padding: 18px 35px;
                border: none;
                border-radius: 12px;
                font-size: 12px;
                font-weight: bold;
                min-width: 140px;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)

        self.purchase_btn = QPushButton("💳 Purchase Credits")
        self.purchase_btn.setEnabled(False)
        self.purchase_btn.clicked.connect(self.purchase_credits)
        self.purchase_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, 
                    stop:0 #28a745, stop:1 #20c997);
                color: white;
                padding: 18px 35px;
                border: none;
                border-radius: 12px;
                font-size: 12px;
                font-weight: bold;
                min-width: 180px;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
                color: #7f8c8d;
            }
            QPushButton:hover:enabled {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, 
                    stop:0 #218838, stop:1 #1ea085);
            }
        """)

        button_layout.addStretch()
        button_layout.addWidget(cancel_btn)
        button_layout.addWidget(self.purchase_btn)
        main_layout.addLayout(button_layout)

        self.setLayout(main_layout)
        
        # Initialize purchase button state since first payment method is selected by default
        self.update_purchase_button_state()

        
    def select_package(self, package):
        self.selected_package = package
        
        # Calculate savings
        base_price = package['credits'] * 0.5  # Base price per credit
        savings = max(0, base_price - package['price'])
        savings_percent = int((savings / base_price) * 100) if base_price > 0 else 0
        
        # Update info display with simple text
        desc = package.get('description', '')
        info_text = f"✅ {package['label']} Selected\n\n{package['credits']} Credits for ${package['price']:.2f}\n${package['price']/package['credits']:.3f} per credit"
        if savings_percent > 0:
            info_text += f"\n💰 {savings_percent}% Savings!"
        if desc:
            info_text += f"\n\n{desc}"
        self.package_info.setText(info_text)
        
        # Check if both package and payment method are selected
        self.update_purchase_button_state()
        
        # Update button states - the button group will handle single selection
        # No need to manually set checked states as the button group handles this
    
    def on_payment_method_selected(self):
        """Called when a payment method is selected"""
        self.update_purchase_button_state()
    
    def update_purchase_button_state(self):
        """Enable purchase button only if both package and payment method are selected"""
        has_package = self.selected_package is not None
        has_payment_method = self.payment_methods.checkedId() != -1
        
        self.purchase_btn.setEnabled(has_package and has_payment_method)
    
    def purchase_credits(self):
        if not self.selected_package:
            return
            
        payment_method = self.payment_methods.checkedId()
        package = self.selected_package
        
        # Handle different payment methods
        if payment_method == 0:  # Stripe - Real payment processing
            self.process_stripe_payment(package)
        elif payment_method == 1:  # PayPal (Coming soon)
            QMessageBox.information(self, "PayPal (Coming soon)", "PayPal checkout will be available soon. Please choose another method.")
            return  # Don't proceed with payment
        elif payment_method == 2:  # Bank Transfer
            self.process_bank_transfer(package)
        elif payment_method == 3:  # Invoice
            self.process_invoice_payment(package)
    
    def process_stripe_payment(self, package):
        """Process payment through Stripe"""
        # Convert package to the format expected by the payment system
        stripe_package = {
            "name": package['label'],
            "credits": package['credits'],
            "price": package['price'],
            "stripe_price_id": self.get_stripe_price_id(package)
        }
        
        # Use the parent's payment processing system
        if hasattr(self.parent(), 'process_payment'):
            self.parent().process_payment(stripe_package)
            # Close the dialog after initiating payment
            self.accept()
        else:
            QMessageBox.critical(self, "Payment Error", 
                               "Payment system not available. Please contact support.")
    
    def process_paypal_payment(self, package):
        """Process payment through PayPal (real via gateway)"""
        try:
            # Use gateway PayPal create to get approval URL
            parent = self.parent()
            if not hasattr(parent, 'api_key_storage'):
                raise Exception("Missing API key storage in parent")
            api_key = parent.api_key_storage.load_api_key() or parent.gen_api_key_input.text().strip()
            if not api_key:
                QMessageBox.warning(self, "No API Key", "Please enter and save your API key first.")
                return
            # For packages, request exact credits via gateway (use package['credits'])
            width, height = 1024, 1024
            resp = requests.post(
                "http://127.0.0.1:9090",
                json={"key": api_key, "width": width, "height": height, "credits": float(package['credits'])},
                timeout=20
            )
            resp.raise_for_status()
            data = resp.json()
            approve_url = data.get('approve_url')
            if not approve_url:
                raise Exception("No approval URL returned")
            # Open in default browser
            import webbrowser
            webbrowser.open(approve_url)
            QMessageBox.information(self, "PayPal", "A browser window has opened to approve the PayPal payment. After approving, click OK to finalize.")
            # After user approves in browser, attempt capture
            capture = requests.post(
                "http://127.0.0.1:9090",
                json={"order_id": data.get('order_id'), "key": api_key},
                timeout=20
            )
            capture.raise_for_status()
            cap = capture.json()
            added = cap.get('added_credits', 0)
            try:
                added_int = int(float(added))
            except Exception:
                added_int = added
            QMessageBox.information(self, "Payment Successful", f"Added {added_int} credits to your account.")
            if hasattr(parent, 'update_credit_display'):
                parent.update_credit_display()
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "PayPal Error", f"Failed to process PayPal payment: {e}")
    
    def process_bank_transfer(self, package):
        """Process bank transfer payment"""
        msg = QMessageBox()
        msg.setWindowTitle("Bank Transfer")
        msg.setIcon(QMessageBox.Information)
        msg.setText(f"Bank Transfer Instructions\n\nPackage: {package['label']}\nCredits: {package['credits']}\nAmount: ${package['price']:.2f}\n\nPlease contact support for bank transfer details.\n\nEmail: support@visionforge.app")
        msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        
        if msg.exec() == QMessageBox.Ok:
            # For institutional payments, we might want to add credits immediately
            # or show a different flow
            QMessageBox.information(self, "Contact Support", 
                                  "Please contact our support team to complete your bank transfer payment.")
    
    def process_invoice_payment(self, package):
        """Process invoice payment"""
        msg = QMessageBox()
        msg.setWindowTitle("Invoice Payment")
        msg.setIcon(QMessageBox.Information)
        msg.setText(f"Invoice Request\n\nPackage: {package['label']}\nCredits: {package['credits']}\nAmount: ${package['price']:.2f}\n\nInvoice will be sent to your registered email.\n\nEmail: billing@visionforge.app")
        msg.setStandardButtons(QMessageBox.Ok | QMessageBox.Cancel)
        
        if msg.exec() == QMessageBox.Ok:
            QMessageBox.information(self, "Invoice Sent", 
                                  "Invoice has been sent to your email address.\nCredits will be added upon payment confirmation.")
    
    def get_stripe_price_id(self, package):
        """Get Stripe price ID for the package"""
        # Use the stripe_price_id from the package data
        return package.get('stripe_price_id', f"price_{package['credits']}_credits")
    
    def simulate_payment_completion(self, package):
        """Simulate payment completion for testing - NO REAL CREDITS ADDED"""
        QMessageBox.warning(self, "Simulated Payment", 
                          f"⚠️ This is a simulated payment for testing.\n\n"
                          f"No real credits were added.\n"
                          f"To enable real payments, configure Stripe API keys.\n\n"
                          f"Package: {package['label']}\n"
                          f"Credits: {package['credits']}\n"
                          f"Price: ${package['price']:.2f}")
        self.accept()
    
    def add_credits_to_gateway(self, credits: int) -> bool:
        """Add credits to the gateway for the current API key"""
        try:
            # Get the parent window to access the API key storage
            parent = self.parent()
            if not parent:
                return False
            
            # Use the parent's API key storage
            api_key = parent.api_key_storage.load_api_key()
            if not api_key:
                logging.error("No API key found for credit addition")
                return False
            
            # Use the fallback system to find a working gateway
            from VisionForge import QwenImageEditClient
            client = QwenImageEditClient("http://127.0.0.1:9090", api_key)
            working_gateway = client.find_working_gateway()
            
            logging.info(f"Adding {credits} credits via gateway: {working_gateway}")
            
            # Get current credit balance first
            balance_response = requests.get(
                f"{working_gateway}/admin/keys",
                headers={"X-Admin-Token": "change-me-admin-token"},
                timeout=10
            )
            
            if balance_response.status_code != 200:
                logging.error(f"Failed to get current balance: {balance_response.status_code}")
                return False
            
            # Find current balance for this API key
            keys_data = balance_response.json()
            current_balance = 0
            for key_info in keys_data.get("keys", []):
                if key_info.get("key") == api_key:
                    current_balance = key_info.get("credits", 0)
                    break
            
            # Calculate new balance
            new_balance = current_balance + credits
            
            # Use the admin endpoint to set credits to new balance using working gateway
            response = requests.post(
                f"{working_gateway}/admin/keys/{api_key}/credits",
                headers={"X-Admin-Token": "change-me-admin-token"},
                json={"credits": new_balance},
                timeout=10
            )
            response.raise_for_status()
            return True
            
        except Exception as e:
            print(f"Failed to add credits to gateway: {e}")
            return False

class SaveImageDialog(QDialog):
    """Dialog for selecting aspect ratio and resize options when saving images"""
    
    def __init__(self, parent=None, is_generation=False):
        super().__init__(parent)
        self.is_generation = is_generation
        self.setWindowTitle("Save Image Options")
        self.setModal(True)
        self.setFixedSize(400, 300)
        
        # Main layout
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Choose Save Options")
        title.setStyleSheet("font-size: 12px; font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(title)
        
        # Aspect ratio selection
        aspect_label = QLabel("Aspect Ratio:")
        aspect_label.setStyleSheet("font-weight: bold; color: #333;")
        layout.addWidget(aspect_label)
        
        self.aspect_ratio_combo = QComboBox()
        self.aspect_ratio_combo.addItems([
            "Original (1024x1024)",
            "1:1 (Square)",
            "4:3 (Landscape)",
            "3:4 (Portrait)", 
            "16:9 (Widescreen)",
            "9:16 (Vertical)",
            "3:2 (Classic)",
            "2:3 (Portrait Classic)",
            "Custom Size"
        ])
        self.aspect_ratio_combo.setCurrentText("Original (1024x1024)")
        self.aspect_ratio_combo.currentTextChanged.connect(self.on_aspect_ratio_changed)
        layout.addWidget(self.aspect_ratio_combo)
        
        # Custom size inputs (initially hidden)
        self.custom_size_widget = QWidget()
        custom_size_layout = QHBoxLayout(self.custom_size_widget)
        self.custom_size_widget.setVisible(False)
        
        width_label = QLabel("Width:")
        width_label.setStyleSheet("font-weight: bold; color: #333;")
        self.custom_width_input = QSpinBox()
        self.custom_width_input.setRange(64, 4096)
        self.custom_width_input.setValue(1024)
        self.custom_width_input.setSuffix("px")
        
        height_label = QLabel("Height:")
        height_label.setStyleSheet("font-weight: bold; color: #333;")
        self.custom_height_input = QSpinBox()
        self.custom_height_input.setRange(64, 4096)
        self.custom_height_input.setValue(1024)
        self.custom_height_input.setSuffix("px")
        
        # Connect width/height changes to maintain aspect ratio
        self.custom_width_input.valueChanged.connect(self.on_custom_width_changed)
        self.custom_height_input.valueChanged.connect(self.on_custom_height_changed)
        
        custom_size_layout.addWidget(width_label)
        custom_size_layout.addWidget(self.custom_width_input)
        custom_size_layout.addWidget(height_label)
        custom_size_layout.addWidget(self.custom_height_input)
        layout.addWidget(self.custom_size_widget)
        
        # Resize method selection
        resize_method_label = QLabel("Resize Method:")
        resize_method_label.setStyleSheet("font-weight: bold; color: #333;")
        layout.addWidget(resize_method_label)
        
        self.resize_method_combo = QComboBox()
        self.resize_method_combo.addItems([
            "Stretch to fit",
            "Crop to fit (center)",
            "Fit with padding (letterbox)",
            "Smart crop (AI-powered)"
        ])
        layout.addWidget(self.resize_method_combo)
        
        # Buttons
        button_box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)
        
        # Set default values
        self.on_aspect_ratio_changed("Original (1024x1024)")
    
    def on_aspect_ratio_changed(self, text):
        """Handle aspect ratio selection change"""
        if text == "Custom Size":
            self.custom_size_widget.setVisible(True)
        else:
            self.custom_size_widget.setVisible(False)
            # Set predefined dimensions based on aspect ratio
            if text == "Original (1024x1024)":
                self.custom_width_input.setValue(1024)
                self.custom_height_input.setValue(1024)
            elif text == "1:1 (Square)":
                self.custom_width_input.setValue(1024)
                self.custom_height_input.setValue(1024)
            elif text == "4:3 (Landscape)":
                self.custom_width_input.setValue(1024)
                self.custom_height_input.setValue(768)
            elif text == "3:4 (Portrait)":
                self.custom_width_input.setValue(768)
                self.custom_height_input.setValue(1024)
            elif text == "16:9 (Widescreen)":
                self.custom_width_input.setValue(1920)
                self.custom_height_input.setValue(1080)
            elif text == "9:16 (Vertical)":
                self.custom_width_input.setValue(1080)
                self.custom_height_input.setValue(1920)
            elif text == "3:2 (Classic)":
                self.custom_width_input.setValue(1200)
                self.custom_height_input.setValue(800)
            elif text == "2:3 (Portrait Classic)":
                self.custom_width_input.setValue(800)
                self.custom_height_input.setValue(1200)

    def on_custom_width_changed(self, value):
        """Handle custom width change - maintain aspect ratio if not custom mode"""
        if self.aspect_ratio_combo.currentText() != "Custom Size":
            # Calculate height based on current aspect ratio
            current_text = self.aspect_ratio_combo.currentText()
            if current_text == "1:1 (Square)":
                self.custom_height_input.setValue(value)
            elif current_text == "4:3 (Landscape)":
                self.custom_height_input.setValue(int(value * 3 / 4))
            elif current_text == "3:4 (Portrait)":
                self.custom_height_input.setValue(int(value * 4 / 3))
            elif current_text == "16:9 (Widescreen)":
                self.custom_height_input.setValue(int(value * 9 / 16))
            elif current_text == "9:16 (Vertical)":
                self.custom_height_input.setValue(int(value * 16 / 9))
            elif current_text == "3:2 (Classic)":
                self.custom_height_input.setValue(int(value * 2 / 3))
            elif current_text == "2:3 (Portrait Classic)":
                self.custom_height_input.setValue(int(value * 3 / 2))

    def on_custom_height_changed(self, value):
        """Handle custom height change - maintain aspect ratio if not custom mode"""
        if self.aspect_ratio_combo.currentText() != "Custom Size":
            # Calculate width based on current aspect ratio
            current_text = self.aspect_ratio_combo.currentText()
            if current_text == "1:1 (Square)":
                self.custom_width_input.setValue(value)
            elif current_text == "4:3 (Landscape)":
                self.custom_width_input.setValue(int(value * 4 / 3))
            elif current_text == "3:4 (Portrait)":
                self.custom_width_input.setValue(int(value * 3 / 4))
            elif current_text == "16:9 (Widescreen)":
                self.custom_width_input.setValue(int(value * 16 / 9))
            elif current_text == "9:16 (Vertical)":
                self.custom_width_input.setValue(int(value * 9 / 16))
            elif current_text == "3:2 (Classic)":
                self.custom_width_input.setValue(int(value * 3 / 2))
            elif current_text == "2:3 (Portrait Classic)":
                self.custom_width_input.setValue(int(value * 2 / 3))
    
    def get_save_options(self):
        """Return the selected save options"""
        return {
            'width': self.custom_width_input.value(),
            'height': self.custom_height_input.value(),
            'resize_method': self.resize_method_combo.currentText()
        }


class QwenImageEditGUI(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        ui_logger.info("Initializing VisionForge GUI...")
        self.setWindowTitle(" Ccode VisionForge v1.1 - AI Image Editor & Generator 🎨")#- RunPod Client v1.0
        self.setMinimumSize(1200, 1000)
        self.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))

        # Create menu bar
        self.create_menu_bar()

        # Initialize theme state
        self.is_dark_theme = True
        
        # Initialize secure API key storage
        self.api_key_storage = SecureApiKeyStorage()
        
        # Initialize connection mode and client
        self.connection_mode = 'VisionForge Server'
        self.client_type = 'visionforge_server'
        self.client = None  # Will be initialized when API key is set
        
        # Startup funnel state
        self.visionforge_connection_verified = False
        self.initial_setup_completed = False
        
        # Apply initial dark theme
        self.apply_dark_theme()

        # Main widget and layout
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)

        # Create main layout
        main_layout = QVBoxLayout(self.central_widget)
        
        # Create tab widget
        self.tab_widget = QTabWidget()
        # Ensure tabs show full titles: no elide, scroll buttons on, and non-expanding tabs
        try:
            from PySide2.QtWidgets import QTabBar
            self.tab_widget.setElideMode(Qt.ElideNone)
            self.tab_widget.setUsesScrollButtons(True)
            # Prefer non-expanding so each tab can size to its content; scrolling will appear if needed
            tb = self.tab_widget.tabBar()
            if tb is not None:
                tb.setExpanding(False)
                tb.setElideMode(Qt.ElideNone)
        except Exception:
            pass
        main_layout.addWidget(self.tab_widget)
        
        # Create status section at the bottom
        self.create_status_section()
        main_layout.addWidget(self.status_widget)

        # Create tabs (only 2 tabs - no middle empty one)
        self.generate_tab = QWidget()
        self.edit_tab = QWidget()
      

        # Create layouts for each tab
        self.generate_tab_layout = QHBoxLayout(self.generate_tab)
        self.edit_tab_layout = QHBoxLayout(self.edit_tab)
        

        # Add tabs (only the working ones) - Generation first, then Edit
        # Note: generate_tab is added in create_image_generation_tab() method
        self.tab_widget.addTab(self.edit_tab, "🖊️ Image Edit")
 

        # Use edit_tab_layout for the main layout
        self.main_layout = self.edit_tab_layout
        self.main_layout.setSpacing(25)  # Increased spacing between sections
        self.main_layout.setContentsMargins(25, 25, 25, 25)  # Increased margins

        # Helper to top-up via PayPal for a given size using the gateway
        def _top_up_via_paypal_for_size(width: int, height: int, amount_override: float | None = None, credits: float | None = None) -> bool:
            try:
                api_key = self.api_key_storage.load_api_key() or self.gen_api_key_input.text().strip()
                if not api_key:
                    QMessageBox.warning(self, "No API Key", "Please enter and save your API key first.")
                    return False
                payload = {"key": api_key, "width": width, "height": height}
                if amount_override is not None:
                    payload["amount_override"] = float(amount_override)
                if credits is not None:
                    payload["credits"] = float(credits)
                resp = requests.post("http://127.0.0.1:9090/infer", json=payload, timeout=20)
                resp.raise_for_status()
                data = resp.json()
                approve_url = data.get("approve_url")
                if not approve_url:
                    QMessageBox.critical(self, "PayPal Error", "Gateway did not return an approval URL.")
                    return False
                import webbrowser
                webbrowser.open(approve_url)
                QMessageBox.information(self, "PayPal", "A browser window has opened to approve the PayPal payment. After approving, click OK to finalize.")
                capture = requests.post("http://127.0.0.1:9090/payments/paypal/capture", json={"order_id": data.get("order_id"), "key": api_key}, timeout=20)
                capture.raise_for_status()
                cap = capture.json()
                added = cap.get("added_credits", 0)
                self.update_credit_display()
                self.update_status(f"✅ Payment successful. Added {added:.1f} credits.", "💳")
                return True
            except Exception as e:
                logging.error(f"PayPal top-up failed: {e}")
                QMessageBox.critical(self, "PayPal Error", f"Top-up failed: {e}")
                return False
        # expose helper
        self._top_up_via_paypal_for_size = _top_up_via_paypal_for_size

        # Left side - Input & Generation Controls
        left_controls_container = QWidget()
        left_controls_container.setMaximumWidth(450)
        left_controls_container.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

        left_controls_layout = QVBoxLayout(left_controls_container)
        left_controls_layout.setSpacing(15)
        left_controls_layout.setAlignment(Qt.AlignTop)  # keep widgets at the top

        # Right side - Settings & Advanced Controls  
        right_controls_container = QWidget()
        right_controls_container.setMaximumWidth(350)
        right_controls_layout = QVBoxLayout(right_controls_container)
        right_controls_layout.setSpacing(15)
        
        # Right side header with theme toggle
        right_header_container = QHBoxLayout()
        
        # Right side header with QFrame for better control
        right_header_frame = QFrame()
        right_header_frame.setStyleSheet("""
            QFrame {
                background-color: #000000;
                border-radius: 6px;
                margin: 2px;
            }
        """)
        right_header_frame.setFixedHeight(35)  # Fixed height for tighter control
        
        right_header_layout = QHBoxLayout(right_header_frame)
        right_header_layout.setContentsMargins(8, 4, 8, 4)  # Tight margins: left, top, right, bottom
        right_header_layout.setSpacing(0)
        
        right_header = QLabel("⚙️ Settings & Controls")
        right_header.setStyleSheet("""
            font-size: 16px; 
            font-weight: bold; 
            color: #ffffff;
            background-color: transparent;
            border: none;
            padding: 0px;
            margin: 0px;
        """)
        right_header.setAlignment(Qt.AlignCenter)
        right_header.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        right_header.setFixedHeight(24)
        right_header_layout.addWidget(right_header)
        
        # Theme toggle button
        self.theme_toggle_btn = QPushButton("☀️ Light")
        self.theme_toggle_btn.clicked.connect(self.toggle_theme)
        self.theme_toggle_btn.setToolTip("Toggle between light and dark themes")
        self.theme_toggle_btn.setStyleSheet("""
            QPushButton {
                background-color: #6f42c1;
                min-width: 80px;
                color: #ffffff;
                font-weight: bold;
                padding: 8px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #5a32a3;
            }
        """)
        
        right_header_container.addWidget(right_header_frame)
        right_header_container.addWidget(self.theme_toggle_btn)
        right_controls_layout.addLayout(right_header_container)

        # Center - Image display
        center_container = QWidget()
        center_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        center_layout = QVBoxLayout(center_container)
        center_layout.setContentsMargins(0, 0, 0, 0)
        
        # Input image display
        self.input_image_header = QLabel("📥 Input Image")
        self.input_image_header.setStyleSheet("""
            font-size: 14px; 
            font-weight: bold; 
            color: #ffffff; 
            padding: 4px 8px; 
            background-color: #000000; 
            border-radius: 6px; 
            margin-bottom: 5px;
        """)
        self.input_image_header.setAlignment(Qt.AlignCenter)
        center_layout.addWidget(self.input_image_header)
        
        self.input_image_label = DragDropImageLabel()
        self.input_image_label.image_dropped.connect(self.handle_image_dropped)
        # Image label has its own click-to-view functionality
        center_layout.addWidget(self.input_image_label)
        
        # Replace the full-width header with a consistent small badge on the image
        self.input_image_header.setVisible(False)
        self.input_image_badge = QLabel("📥 Input Image", self.input_image_label)
        _badge_style = """
            QLabel {
                background-color: rgba(0, 0, 0, 180);
            color: #ffffff; 
                font-size: 12px;
                font-weight: bold;
                padding: 4px 8px;
            border-radius: 6px; 
            }
        """
        self.input_image_badge.setStyleSheet(_badge_style)
        self.input_image_badge.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.input_image_badge.setMinimumWidth(130)
        self.input_image_badge.setWordWrap(False)
        self.input_image_badge.adjustSize()
        self.input_image_badge.move(10, 10)
        self.input_image_badge.show()
        
        # Add some spacing between input and generated image areas
        center_layout.addSpacing(10)
        
        # Image display
        self.image_label = ClickableImageLabel()
        self.image_label.setAlignment(Qt.AlignCenter)
        # Image label has its own click-to-view functionality
        self.image_label.setStyleSheet("""
            QLabel {
                background-color: #2d2d2d;
                border: 2px solid #404040;
                border-radius: 8px;
                color: #808080;
            }
        """)
        self.image_label.setMinimumSize(400, 400)
        self.image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.image_label.setMaximumHeight(400)
        self.image_label.setText("Edited images will appear here")
        center_layout.addWidget(self.image_label)

        # Overlay "Edited Image" label directly on the image
        self.edited_image_badge = QLabel("🎨 Edited Image", self.image_label)
        self.edited_image_badge.setStyleSheet(_badge_style)
        self.edited_image_badge.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.edited_image_badge.setMinimumWidth(130)
        self.edited_image_badge.setWordWrap(False)
        self.edited_image_badge.adjustSize()
        # Position at top-left corner with a small margin
        self.edited_image_badge.move(10, 10)
        self.edited_image_badge.show()
        
        # Add image controls below the image
        image_controls = QHBoxLayout()
        self.save_btn = QPushButton("💾 Save Image")
        self.save_btn.clicked.connect(self.save_image)
        self.save_btn.setEnabled(False)
        self.save_btn.setToolTip("Save the edited image to your computer with custom aspect ratio and size options.")
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                min-width: 120px;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:disabled {
                background-color: #6c757d;
                color: #ffffff;
            }
        """)
        image_controls.addWidget(self.save_btn)
        image_controls.addStretch()
        center_layout.addLayout(image_controls)

        # LEFT SIDE: Input & Generation Controls
        
        # Left side header with QFrame for better control
        left_header_frame = QFrame()
        left_header_frame.setStyleSheet("""
            QFrame {
                background-color: #000000;
                border-radius: 6px;
                margin: 2px;
            }
        """)
        left_header_frame.setFixedHeight(35)  # Fixed height for tighter control
        
        left_header_layout = QHBoxLayout(left_header_frame)
        left_header_layout.setContentsMargins(8, 4, 8, 4)  # Tight margins: left, top, right, bottom
        left_header_layout.setSpacing(0)
        
        left_header = QLabel("🎨 Image Editing Controls")
        left_header.setStyleSheet("""
            font-size: 16px; 
            font-weight: bold; 
            color: #ffffff;
            background-color: transparent;
            border: none;
            padding: 0px;
            margin: 0px;
        """)
        left_header.setAlignment(Qt.AlignCenter)
        left_header.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        left_header.setFixedHeight(24)
        left_header_layout.addWidget(left_header)
        
        left_controls_layout.addWidget(left_header_frame)
        
        # Note: RunPod Configuration is now only in the Generation tab
        # The Image Edit tab will use the Generation tab's RunPod configuration
        # runpod_note = QLabel("💡 Configure Sever settings in the Generation tab")
        # runpod_note.setStyleSheet("""
        #     QLabel {
        #         color: #17a2b8;
        #         font-size: 12px;
        #         padding: 8px;
        #         background-color: #1a1a1a;
        #         border-radius: 5px;
        #         border: 1px solid #17a2b8;
        #     }
        # """)
        # runpod_note.setAlignment(Qt.AlignCenter)
        # runpod_note.setWordWrap(True)
        # left_controls_layout.addWidget(runpod_note)

        # Input Image Section
        input_image_group = QGroupBox("🖼️ Input Image")
        input_image_layout = QVBoxLayout(input_image_group)
        
        # # Workflow explanation
        # workflow_info = QLabel("💡 Workflow: Select an image → Add edit prompt → Adjust settings → Generate")
        # workflow_info.setStyleSheet("color: #17a2b8; font-size: 12px; padding: 5px; background-color: #1a1a1a; border-radius: 4px;")
        # workflow_info.setWordWrap(True)
        # input_image_layout.addWidget(workflow_info)
        
        # API limitation notice
        api_notice = QLabel("⚠️ Note: VisionForge-Edit API requires image URLs. Use '☁️ Google Drive' button for local files.")
        api_notice.setObjectName("small10")
        # Remove hardcoded dark background - let it use the theme system
        api_notice.setStyleSheet("color: #ffc107; padding: 5px; border-radius: 4px;")
        api_notice.setWordWrap(True)
        input_image_layout.addWidget(api_notice)
        
        # Use Generated Image checkbox
        self.use_generated_image_checkbox = QCheckBox("🔄 Use Generated Image")
        self.use_generated_image_checkbox.setToolTip("Check this to use the image generated in the 'Image Generate' tab as input for editing. This creates a seamless workflow from generation to editing.")
        self.use_generated_image_checkbox.setObjectName("small10")
        self.use_generated_image_checkbox.setStyleSheet("""
            QCheckBox {
                color: #17a2b8;
                padding: 5px;
                font-weight: bold;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #17a2b8;
                border-radius: 4px;
                background-color: #1a1a1a;
            }
            QCheckBox::indicator:checked {
                background-color: #17a2b8;
                border-color: #17a2b8;
            }
        """)
        self.use_generated_image_checkbox.stateChanged.connect(self.toggle_generated_image_usage)
        input_image_layout.addWidget(self.use_generated_image_checkbox)
        
        self.input_image_path_label = QLabel("No image selected")
        self.input_image_path_label.setStyleSheet("color: #808080; font-style: italic;")
        input_image_layout.addWidget(self.input_image_path_label)
        
        # Create a vertical layout for buttons to prevent overlap
        input_image_buttons = QVBoxLayout()
        input_image_buttons.setSpacing(8)  # Add spacing between buttons
        
        # First row - Select and Clear buttons
        first_row = QHBoxLayout()
        first_row.setSpacing(10)  # Add spacing between buttons in the row
        
        self.select_image_btn = QPushButton("📁 Select Image")
        self.select_image_btn.clicked.connect(self.select_input_image)
        self.select_image_btn.setEnabled(True)
        self.select_image_btn.setMinimumWidth(120)
        self.select_image_btn.setToolTip("Select a local image file from your computer to edit. Supported formats: PNG, JPG, JPEG, BMP, TIFF")
        self.select_image_btn.setStyleSheet("""
            QPushButton {
                background-color: #0078d4;
                min-width: 120px;
                color: #ffffff;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #106ebe;
            }
        """)
        first_row.addWidget(self.select_image_btn)
        
        self.clear_image_btn = QPushButton("🗑️ Clear")
        self.clear_image_btn.clicked.connect(self.clear_input_image)
        self.clear_image_btn.setMinimumWidth(80)
        self.clear_image_btn.setToolTip("Clear the currently selected input image and reset the image display area")
        self.clear_image_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                min-width: 80px;
                color: #ffffff;
                font-weight: bold;
                padding: 8px;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
        """)
        first_row.addWidget(self.clear_image_btn)
        input_image_buttons.addLayout(first_row)
        
        # Second row - Sample Image button
        self.sample_image_btn = QPushButton("🧪 Sample Image")
        self.sample_image_btn.clicked.connect(self.use_sample_image)
        self.sample_image_btn.setToolTip("Use a sample image from Sever for testing. This is useful when you want to test the API without uploading your own image.")
        self.sample_image_btn.setStyleSheet("""
            QPushButton {
                background-color: #6f42c1;
                min-width: 120px;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #5a32a3;
            }
        """)
        input_image_buttons.addWidget(self.sample_image_btn)
        
        # Third row - Google Drive button
        self.upload_hosting_btn = QPushButton("☁️ Google Drive")
        self.upload_hosting_btn.clicked.connect(self.upload_to_hosting)
        self.upload_hosting_btn.setToolTip("Upload your local image to Google Drive and make it publicly accessible. This is required because the VisionForge-Edit API needs a public URL to access your image.")
        self.upload_hosting_btn.setStyleSheet("""
            QPushButton {
                background-color: #fd7e14;
                min-width: 120px;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #e55a00;
            }
        """)
        input_image_buttons.addWidget(self.upload_hosting_btn)
        
        # Google Drive button is already added above (upload_hosting_btn)
        
        input_image_layout.addLayout(input_image_buttons)
        
        left_controls_layout.addWidget(input_image_group)

        # Generation Parameters Section
        params_group = QGroupBox("🎨 Editing Parameters")
        params_layout = QVBoxLayout(params_group)
        
        # Prompt section
        prompt_label = QLabel("✏️")
        prompt_label.setStyleSheet("font-weight: bold; font-size: 16px;")
        prompt_label.setToolTip("Edit Prompt: Describe what changes you want to make to the image")
        prompt_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        prompt_label.setFixedHeight(20)
        params_layout.addWidget(prompt_label)
        
        # prompt_info = QLabel("💡 Be explicit about what to change vs. what must remain the same")
        # prompt_info.setStyleSheet("color: #17a2b8; font-size: 12px; padding: 3px; background-color: #1a1a1a; border-radius: 3px;")
        # prompt_info.setWordWrap(True)
        # params_layout.addWidget(prompt_info)
        
        self.prompt_input = QTextEdit()
        self.prompt_input.setPlaceholderText("e.g., 'change the coat color to light grey' or 'replace text with SPRING SALE'")
        self.prompt_input.setMaximumHeight(80)
        self.prompt_input.setLineWrapMode(QTextEdit.WidgetWidth)
        self.prompt_input.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.prompt_input.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.prompt_input.setToolTip("Describe what changes you want to make to the image. Be specific about what to change vs. what must remain the same. The more detailed your prompt, the better the results.")
        params_layout.addWidget(self.prompt_input)
        
        # Audio recording widget for prompt input
        self.prompt_audio_recorder = AudioRecorderWidget(self.prompt_input)
        params_layout.addWidget(self.prompt_audio_recorder)
        
        # Negative Prompt section
        negative_label = QLabel("🚫")
        negative_label.setStyleSheet("font-weight: bold; margin-top: 10px; font-size: 16px;")
        negative_label.setToolTip("Negative Prompt: Describe elements you want to avoid in the edited image")
        negative_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        negative_label.setFixedHeight(20)
        params_layout.addWidget(negative_label)
        
        self.negative_prompt_input = QTextEdit()
        self.negative_prompt_input.setPlaceholderText("Describe what you DON'T want in the edited image")
        self.negative_prompt_input.setMaximumHeight(60)
        self.negative_prompt_input.setLineWrapMode(QTextEdit.WidgetWidth)
        self.negative_prompt_input.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.negative_prompt_input.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.negative_prompt_input.setToolTip("Describe what you DON'T want to appear in the edited image. This helps the AI avoid unwanted elements or styles.")
        params_layout.addWidget(self.negative_prompt_input)
        
        left_controls_layout.addWidget(params_group)

        # Image Settings Section
        image_settings_group = QGroupBox("📐 Image Settings")
        image_settings_layout = QVBoxLayout(image_settings_group)
        
        # Output Format
        format_label = QLabel("📁 Output Format")
        format_label.setStyleSheet("font-weight: bold; font-size: 14px;")
        format_label.setToolTip("Output Format: Choose the file format for the edited image output")
        image_settings_layout.addWidget(format_label)
        
        self.output_format_combo = QComboBox()
        self.output_format_combo.addItems(["png", "jpg", "webp"])
        self.output_format_combo.setCurrentText("png")
        self.output_format_combo.setToolTip("Select the output image format. PNG offers lossless quality, JPG is smaller, WebP provides good compression.")
        image_settings_layout.addWidget(self.output_format_combo)
        
        # Size override (optional)
        size_label = QLabel("📏 Size Override")
        size_label.setStyleSheet("font-weight: bold; margin-top: 10px; font-size: 14px;")
        # size_label.setToolTip("Size Override (optional): Override the original image dimensions with custom size")
        image_settings_layout.addWidget(size_label)
        
        # size_info = QLabel("💡 Leave empty to keep original size, or specify square size as W*H (e.g., 1024*1024)")
        # size_info.setStyleSheet("color: #17a2b8; font-size: 12px; padding: 3px; background-color: #1a1a1a; border-radius: 3px;")
        # size_info.setWordWrap(True)
        # image_settings_layout.addWidget(size_info)
        
        # Replace free-text with dropdown sizes for consistency with generate tab
        self.size_input = QComboBox()
        # Remove hardcoded styling - let it use the theme system
        self.size_input.addItems(["(keep original)", "1024*1024"]) 
        self.size_input.setCurrentText("(keep original)")
        self.size_input.setToolTip("Select output size for edited image: keep original dimensions or resize to 1024x1024.")
        image_settings_layout.addWidget(self.size_input)
        
        # CFG Scale
        cfg_scale_label = QLabel("🎯 How close to follow prompt")
        cfg_scale_label.setStyleSheet("font-weight: bold;  margin-top: 10px; font-size: 12px;")#color: #ffffff;
        cfg_scale_label.setToolTip("CFG Scale: Controls how closely the model follows the prompt. Higher values = more prompt adherence")
        image_settings_layout.addWidget(cfg_scale_label)
        
        self.cfg_scale_spin = QDoubleSpinBox()
        self.cfg_scale_spin.setRange(1.0, 20.0)
        self.cfg_scale_spin.setValue(4.0)
        self.cfg_scale_spin.setSingleStep(0.5)
        self.cfg_scale_spin.setDecimals(1)
        self.cfg_scale_spin.setToolTip("CFG Scale controls prompt adherence. 4.0 is recommended for most cases. Higher = more prompt following, lower = more creative freedom.")
        image_settings_layout.addWidget(self.cfg_scale_spin)
        
        # Inference Steps
        steps_label = QLabel("⚙️ How long to process")
        steps_label.setStyleSheet("font-weight: bold; margin-top: 10px; font-size: 14px;")#color: #ffffff;
        steps_label.setToolTip("Inference Steps: Number of denoising steps. More steps = higher quality but slower")
        image_settings_layout.addWidget(steps_label)
        
        self.inference_steps_spin = QSpinBox()
        self.inference_steps_spin.setRange(10, 100)
        self.inference_steps_spin.setValue(50)
        self.inference_steps_spin.setToolTip("Number of denoising steps. 50 is recommended for good quality. More steps = better quality but slower processing.")
        image_settings_layout.addWidget(self.inference_steps_spin)
        
        right_controls_layout.addWidget(image_settings_group)

        # Advanced Parameters Section (Collapsible)
        advanced_collapsible = CollapsibleBox("⚙️ Advanced Parameters", hide_widget=image_settings_group)
        advanced_layout = QVBoxLayout()
        advanced_collapsible.setContentLayout(advanced_layout)
        
        # Variation (Seed)
        seed_label = QLabel("🎲 Variation:")
        seed_label.setStyleSheet("font-weight: bold; font-size: 12px;")
        seed_label.setToolTip("Variation: Control the randomness of the AI generation. Use -1 for random results, or set a specific number for reproducible results.")
        advanced_layout.addWidget(seed_label)
        
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(-1, 2147483647)
        self.seed_spin.setValue(-1)
        self.seed_spin.setToolTip("Set to -1 for random variation each time, or use a specific number to get the same result repeatedly. Useful for fine-tuning edits.")
        advanced_layout.addWidget(self.seed_spin)
        
        # Safety Checker
        self.safety_checker_checkbox = QCheckBox("Enable Safety Checker")
        self.safety_checker_checkbox.setChecked(True)
        self.safety_checker_checkbox.setToolTip("Enable content safety checks to filter out inappropriate content. Recommended to keep enabled.")
        self.safety_checker_checkbox.setStyleSheet("""
            QCheckBox {
                color: #0078d4;
                font-size: 12px;
                padding: 5px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #404040;
                border-radius: 4px;
                background-color: #3c3c3c;
            }
            QCheckBox::indicator:checked {
                background-color: #0078d4;
                border-color: #0078d4;
            }
        """)
        # color: #ffffff;
        # font-size: 14px;
        advanced_layout.addWidget(self.safety_checker_checkbox)
        
        # Auto-use edited image as input checkbox
        self.auto_use_edited_checkbox = QCheckBox("🔄 Use Edited Image as Input")
        self.auto_use_edited_checkbox.setChecked(False)
        self.auto_use_edited_checkbox.setToolTip("When checked, automatically use the edited image as input for the next edit. This creates a seamless iterative editing workflow.")
        self.auto_use_edited_checkbox.setStyleSheet("""
            QCheckBox {
                color: #17a2b8;
                font-size: 12px;
                padding: 5px;
                font-weight: bold;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #17a2b8;
                border-radius: 4px;
                background-color: #1a1a1a;
            }
            QCheckBox::indicator:checked {
                background-color: #17a2b8;
                border-color: #17a2b8;
            }
        """)
                # Ensure small10 elements persist
        # try:
        #     self.setStyleSheet(self.styleSheet() + "\n#small10 { font-size: 12px; }")
        # except Exception:
        #     pass
        advanced_layout.addWidget(self.auto_use_edited_checkbox)
        
        # # Auto-workflow info
        # auto_workflow_info = QLabel("💡 When enabled, edited images will automatically become input for the next edit, creating a seamless iterative editing workflow.")
        # auto_workflow_info.setStyleSheet("color: #17a2b8; font-size: 12px; padding: 3px; background-color: #1a1a1a; border-radius: 3px;")
        # auto_workflow_info.setWordWrap(True)
        # advanced_layout.addWidget(auto_workflow_info)
        
        right_controls_layout.addWidget(advanced_collapsible)
        
        # Store reference for theme styling
        self.advanced_collapsible = advanced_collapsible

        # Add spacing before progress and buttons section
        # --- Credit System ---
        self.user = UserCredits()
        
        # Initialize payment and auth handlers
        self.payment_handler = StripePaymentHandler()
        self.auth_handler = UserAuth()
        
        # Load default save directory preference
        self.default_save_dir = self.load_save_directory_preference()
        
        self.credits_label = QLabel("Credits: --")
        self.credits_label.setStyleSheet("font-weight: bold; color: #28a745; font-size: 12px;")
        self.credits_label.setMinimumWidth(120)  # Ensure enough space for credit display

        self.buy_btn = QPushButton("💳 Buy Credits")
        self.buy_btn.clicked.connect(self.show_credit_purchase_dialog)
        self.buy_btn.setToolTip("Open the credit purchase dialog to buy more credits for image processing. Credits are used for both image editing and generation.")
        self.buy_btn.setStyleSheet("""
            QPushButton {
                background-color: #ffc107;
                color: #000000;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #e0a800;
            }
        """)

        self.verify_payment_btn = QPushButton("✅ Verify Payment")
        self.verify_payment_btn.clicked.connect(self.verify_payment_completion)
        self.verify_payment_btn.setToolTip("Verify that your payment has been processed and add the purchased credits to your account.")
        self.verify_payment_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        self.verify_payment_btn.setVisible(False)  # Hidden by default

        credits_layout = QHBoxLayout()
        credits_layout.addWidget(self.credits_label)
        credits_layout.addStretch(1)  # Reduced stretch
        credits_layout.addWidget(self.verify_payment_btn)
        credits_layout.addWidget(self.buy_btn)
        credits_layout.setSpacing(10)  # Add some spacing between elements

        right_controls_layout.addLayout(credits_layout)

        right_controls_layout.addSpacing(20)

        # Progress and Buttons Section
        progress_buttons_group = QGroupBox("🎯 Generation Controls")
        progress_buttons_layout = QVBoxLayout(progress_buttons_group)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("Idle")
        self.progress_bar.setToolTip("Shows the progress of the image editing process. The bar fills as the AI processes your image.")
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 2px solid #404040;
                border-radius: 6px;
                text-align: center;
                background-color: #3c3c3c;
                color: #ffffff;
                font-weight: bold;
                min-height: 25px;
            }
            QProgressBar::chunk {
                background-color: #0078d4;
            }
        """)
        progress_buttons_layout.addWidget(self.progress_bar)
        
        # Generation buttons
        button_layout = QVBoxLayout()
        button_layout.setSpacing(10)
        
        self.generate_btn = QPushButton("🎨 Edit Image")
        self.generate_btn.clicked.connect(self.edit_image)
        self.generate_btn.setToolTip("Start the image editing process using the VisionForge-Edit AI model. Make sure you have selected an input image and entered a prompt first.")
        self.generate_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                min-height: 45px;
                font-size: 12px;
                color: #ffffff;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:disabled {
                background-color: #6c757d;
                color: #ffffff;
            }
        """)
        
        self.cancel_btn = QPushButton("❌ Cancel Editing")
        self.cancel_btn.clicked.connect(self.cancel_editing)
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.setToolTip("Cancel the current image editing process. This will stop the AI processing and reset the interface.")
        self.cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                min-height: 40px;
                color: #ffffff;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
            QPushButton:disabled {
                background-color: #6c757d;
                color: #ffffff;
            }
        """)
        
        button_layout.addWidget(self.generate_btn)
        button_layout.addWidget(self.cancel_btn)
        progress_buttons_layout.addLayout(button_layout)
        
        right_controls_layout.addWidget(progress_buttons_group)

        # Add all containers to main layout
        self.main_layout.addWidget(left_controls_container, 2)    # Left side (increased from 1 to 2)
        self.main_layout.addWidget(center_container, 3)           # Center (image) (increased from 2 to 3)
        self.main_layout.addWidget(right_controls_container, 1)   # Right side

        # State
        self.current_image = None
        self.current_metadata = None
        self.image_editor = None
        self.input_image_path = None
        self.local_server = None  # Reference to local HTTP server
        
        # Generated image state for cross-tab usage
        self.generated_image_data = None
        self.generated_image_metadata = None
        
        # Google Drive folder URL for image hosting
        self.google_drive_folder_url = "https://drive.google.com/drive/folders/1s9Jufdw8WYWsmd4WY6uaIM69OcoXjSTn?usp=drive_link"
        
        # Initialize Google Drive integration
        self.setup_google_drive()
        
        # Create the image generation tab
        self.create_image_generation_tab()
        
        # Show initial save directory in status
        self.update_status(f"📂 Default save directory: {self.default_save_dir}", "📂")
        
        # Add emoji size styling to make all emojis larger
        current_style = self.styleSheet()
        emoji_style = """
            QLabel, QPushButton, QCheckBox, QGroupBox {
                font-size: 12px;
            }
        """
        self.setStyleSheet(current_style + emoji_style)
        # Make tab titles a bit smaller than global and enforce policies
        self.apply_tab_font_size(14)
        self.enforce_tab_policies()
        self.apply_tab_styles(14, 32)
        self.ensure_overlay_badges_layout()
        # Global small-font class to survive theme toggles
        try:
            self.setStyleSheet(self.styleSheet() + "\n#small10 { font-size: 12px; }")
        except Exception:
            pass

    def apply_tab_font_size(self, size: int = 16) -> None:
        """Ensure tab titles are slightly smaller than global emoji size."""
        try:
            self.setStyleSheet(self.styleSheet() + f"\nQTabBar::tab {{ font-size: {size}px; padding-left: 32px; padding-right: 32px; }}")
        except Exception:
            pass

    def enforce_tab_policies(self) -> None:
        """Re-assert tab behaviors that prevent truncation across theme changes."""
        try:
            self.tab_widget.setElideMode(Qt.ElideNone)
            self.tab_widget.setUsesScrollButtons(True)
            tb = self.tab_widget.tabBar()
            if tb is not None:
                tb.setExpanding(False)
                tb.setElideMode(Qt.ElideNone)
            # Also re-apply tab sizing and style after policy changes
            self.apply_tab_styles()
        except Exception:
            pass

    def ensure_overlay_badges_layout(self) -> None:
        """Resize overlay badges based on current font so text is not cut off."""
        try:
            from PySide2.QtGui import QFontMetrics
        except Exception:
            QFontMetrics = None

        def _resize_badge(badge: QLabel) -> None:
            if badge is None:
                return
            try:
                if QFontMetrics is not None:
                    fm = QFontMetrics(badge.font())
                    # Add horizontal padding (same as style: 4px left/right -> 8 total)
                    text_width = fm.width(badge.text()) if hasattr(QFontMetrics, 'width') else fm.horizontalAdvance(badge.text())
                    badge.setMinimumWidth(int(text_width) + 16)
                badge.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
                badge.adjustSize()
            except Exception:
                pass

        try:
            if hasattr(self, 'input_image_badge') and isinstance(self.input_image_badge, QLabel):
                _resize_badge(self.input_image_badge)
            if hasattr(self, 'edited_image_badge') and isinstance(self.edited_image_badge, QLabel):
                _resize_badge(self.edited_image_badge)
        except Exception:
            pass

    def apply_tab_styles(self, font_size: int = 14, horizontal_padding: int = 32) -> None:
        """Ensure tab font size/padding are consistent and wide enough for full titles in any theme."""
        try:
            tb = self.tab_widget.tabBar()
            if tb is None:
                return
            from PySide2.QtGui import QFontMetrics
            fm = QFontMetrics(tb.font())
            max_text_width = 0
            for i in range(self.tab_widget.count()):
                text = self.tab_widget.tabText(i)
                try:
                    text_width = fm.horizontalAdvance(text)
                except Exception:
                    text_width = fm.width(text)  # deprecated fallback
                if text_width > max_text_width:
                    max_text_width = text_width
            min_width = int(max_text_width + (horizontal_padding * 2))
            tb.setStyleSheet(
                f"""
                QTabBar::tab, QTabBar::tab:selected, QTabBar::tab:hover {{
                    font-size: {font_size}px;
                    padding-left: {horizontal_padding}px;
                    padding-right: {horizontal_padding}px;
                    min-width: {min_width}px;
                }}
                """
            )
        except Exception:
            pass

    def get_emoji_style(self, size: int = 18) -> str:
        """Return a stylesheet snippet that enlarges emoji-bearing widget fonts globally, including menus."""
        return f"""
            QLabel, QPushButton, QCheckBox, QGroupBox, QToolButton, QTabBar::tab, QMenuBar, QMenu, QMenu::item {{
                font-size: {size}px;
            }}
        """

    def _text_has_emoji(self, text: str) -> bool:
        """Lightweight check for the common emoji set used in the UI."""
        if not text:
            return False
        emoji_chars = "🎲⚙️🔄🎨✏️📥📁🎯📏🧠🔍🗑️💾🔑❓ℹ️📖💳🛒💰✅🚫⏳📂"
        return any(ch in text for ch in emoji_chars)

    def apply_emoji_scaling(self, size: int = 18) -> None:
        """Force emoji/icon text to a consistent size across themes and per-widget styles."""
        # 1) Append global menu and common widget scaling so theme switches keep size
        try:
            self.setStyleSheet(self.styleSheet() + self.get_emoji_style(size))
        except Exception:
            pass

        # 2) Ensure menus also scale (menu actions render inside QMenu/QMenuBar)
        try:
            menubar = self.menuBar()
            menubar.setStyleSheet((menubar.styleSheet() or "") + f"QMenuBar, QMenu, QMenu::item {{ font-size: {size}px; }}")
        except Exception:
            pass

        # 3) For widgets that set their own smaller font-size, append an overriding rule per-widget
        from PySide2.QtWidgets import QLabel as _QLabel, QPushButton as _QPushButton, QCheckBox as _QCheckBox, QGroupBox as _QGroupBox, QToolButton as _QToolButton
        widget_types = (_QLabel, _QPushButton, _QCheckBox, _QGroupBox, _QToolButton)
        for widget_type in widget_types:
            for widget in self.findChildren(widget_type):
                try:
                    if isinstance(widget, _QGroupBox):
                        text = widget.title()
                    else:
                        # QLabel/QPushButton/QCheckBox/QToolButton
                        text = widget.text()
                except Exception:
                    text = ""

                if not self._text_has_emoji(text):
                    continue

                existing = widget.styleSheet() or ""
                selector = widget.metaObject().className() or "*"
                # Append an overriding rule at the end of the widget's own stylesheet
                widget.setStyleSheet(existing + f"\n{selector} {{ font-size: {size}px; }}")

    def apply_light_theme(self):
        """Apply light theme with black text"""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
                color: #000000;
                font-size: 12px;
            }
            QWidget {
                background-color: #f5f5f5;
                color: #000000;
                font-size: 12px;
            }
            QComboBox {
                background-color: #ffffff;
                color: #000000;
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox QAbstractItemView {
                background-color: #ffffff;
                color: #000000;
                selection-background-color: #0078d4;
                selection-color: #ffffff;
                font-size: 12px;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #cccccc;
                border-radius: 8px;
                margin-top: 1ex;
                padding-top: 10px;
                background-color: #ffffff;
                font-size: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #0078d4;
                font-size: 12px;
            }
            QLabel {
                color: #000000;
                background-color: transparent;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #ffffff;
                border: 2px solid #cccccc;
                border-radius: 6px;
                padding: 8px;
                color: #000000;
                font-size: 12px;
            }
            QLineEdit:focus {
                border-color: #0078d4;
            }
            QTextEdit {
                background-color: #ffffff;
                border: 2px solid #cccccc;
                border-radius: 6px;
                padding: 8px;
                color: #000000;
                font-size: 12px;
            }
            QTextEdit:focus {
                border-color: #0078d4;
            }
            QSpinBox, QDoubleSpinBox {
                background-color: #ffffff;
                border: 2px solid #cccccc;
                border-radius: 6px;
                padding: 6px;
                color: #000000;
                font-size: 12px;
            }
            QSpinBox:focus, QDoubleSpinBox:focus {
                border-color: #0078d4;
            }
            QComboBox {
                background-color: #ffffff;
                border: 2px solid #cccccc;
                border-radius: 6px;
                padding: 6px;
                color: #000000;
                font-size: 12px;
            }
            QComboBox:focus {
                border-color: #0078d4;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #000000;
                margin-right: 5px;
            }
            QPushButton {
                background-color: #0078d4;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                color: #ffffff;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #106ebe;
            }
            QPushButton:pressed {
                background-color: #005a9e;
            }
            QPushButton:disabled {
                background-color: #6c757d;
                color: #ffffff;
            }
            QProgressBar {
                border: 2px solid #cccccc;
                border-radius: 6px;
                text-align: center;
                background-color: #ffffff;
                color: #000000;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #0078d4;
            }
            QCheckBox {
                color: #000000;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #cccccc;
                border-radius: 4px;
                background-color: #ffffff;
            }
            QCheckBox::indicator:checked {
                background-color: #0078d4;
                border-color: #0078d4;
            }
            QTabWidget::pane {
                border: 1px solid #cccccc;
                background-color: #ffffff;
            }
            QTabBar::tab {
                background-color: #f0f0f0;
                color: #000000;
                padding: 12px 28px;
                margin-right: 3px;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                border: 1px solid #cccccc;
                font-weight: bold;
                font-size: 13px;
                min-width: 120px;
            }
            QTabBar::tab:selected {
                background-color: #0078d4;
                color: #ffffff;
                border-bottom: 3px solid #ffffff;
                border-left: 1px solid #0078d4;
                border-right: 1px solid #0078d4;
                border-top: 1px solid #0078d4;
                font-weight: bold;
            }
            QTabBar::tab:hover {
                background-color: #e0e0e0;
                color: #000000;
                border-color: #999999;
            }
            QMenuBar {
                background-color: #f8f9fa;
                color: #000000;
                border-bottom: 1px solid #cccccc;
                font-size: 12px;
            }
            QMenuBar::item {
                background-color: transparent;
                padding: 4px 8px;
                color: #000000;
            }
            QMenuBar::item:selected {
                background-color: #0078d4;
                color: #ffffff;
                border-radius: 4px;
            }
            QMenuBar::item:pressed {
                background-color: #106ebe;
                color: #ffffff;
            }
            QMenu {
                background-color: #ffffff;
                color: #000000;
                border: 1px solid #cccccc;
                border-radius: 4px;
                font-size: 12px;
            }
            QMenu::item {
                padding: 6px 20px;
                color: #000000;
            }
            QMenu::item:selected {
                background-color: #0078d4;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background-color: #cccccc;
                margin: 4px 8px;
            }
        """)
        # Re-apply sizing after theme change
        self.apply_emoji_scaling(18)
        self.apply_tab_font_size(14)
        self.enforce_tab_policies()
        self.apply_tab_styles(14, 32)
        self.ensure_overlay_badges_layout()
        # Ensure small10 elements persist
        try:
            self.setStyleSheet(self.styleSheet() + "\n#small10 { font-size: 12px; }")
        except Exception:
            pass
        
        # Update image view backgrounds to white
        if hasattr(self, 'input_image_label'):
            self.input_image_label.setStyleSheet("""
                QLabel {
                    background-color: #ffffff;
                    border: 2px solid #cccccc;
                    border-radius: 8px;
                    color: #808080;
                }
            """)

        # Update generation logo for light theme
        if hasattr(self, 'gen_logo_label'):
            self.update_generation_logo()
        if hasattr(self, 'image_label'):
            self.image_label.setStyleSheet("""
                QLabel {
                    background-color: #ffffff;
                    border: 2px solid #cccccc;
                    border-radius: 8px;
                    color: #808080;
                }
            """)
        if hasattr(self, 'gen_image_label'):
            self.gen_image_label.setStyleSheet("""
                QLabel {
                    background-color: #ffffff;
                    border: 2px solid #cccccc;
                    border-radius: 8px;
                    color: #808080;
                }
            """)
        
        # Update generation tab elements for light theme
        if hasattr(self, 'gen_safety_checker_checkbox'):
            self.gen_safety_checker_checkbox.setStyleSheet("""
                QCheckBox {
                    color: #0078d4 !important;
                    font-size: 12px;
                    padding: 5px;
                }
                QCheckBox::indicator {
                    width: 18px;
                    height: 18px;
                    border: 2px solid #cccccc;
                    border-radius: 4px;
                    background-color: #ffffff;
                }
                QCheckBox::indicator:checked {
                    background-color: #0078d4;
                    border-color: #0078d4;
                }
            """)

        # Ensure Generation Parameters text inputs match light theme (white bg, black text)
        if hasattr(self, 'gen_prompt_input'):
            self.gen_prompt_input.setStyleSheet(
                """
                QTextEdit {
                    background-color: #ffffff;
                    border: 2px solid #cccccc;
                    border-radius: 5px;
                    padding: 8px;
                    color: #000000;
                    font-size: 12px;
                }
                QTextEdit:focus {
                    border-color: #0078d4;
                }
                """
            )
        if hasattr(self, 'gen_negative_prompt_input'):
            self.gen_negative_prompt_input.setStyleSheet(
                """
                QTextEdit {
                    background-color: #ffffff;
                    border: 2px solid #cccccc;
                    border-radius: 5px;
                    padding: 8px;
                    color: #000000;
                    font-size: 12px;
                }
                QTextEdit:focus {
                    border-color: #0078d4;
                }
                """
            )
        
        # Update Image Settings and Advanced Parameters sections for light theme
        if hasattr(self, 'gen_image_settings_group'):
            self.gen_image_settings_group.setStyleSheet("""
                QGroupBox {
                    font-weight: bold;
                    border: 2px solid #cccccc;
                    border-radius: 8px;
                    margin-top: 1ex;
                    padding-top: 8px;
                    padding-left: 8px;
                    padding-right: 8px;
                    padding-bottom: 8px;
                    background-color: #ffffff;
                }
                QGroupBox::title {
                    subcontrol-origin: margin;
                    left: 10px;
                    padding: 0 5px 0 5px;
                    color: #000000;
                }
                QGroupBox::indicator {
                    width: 13px;
                    height: 13px;
                }
                QGroupBox::indicator:unchecked {
                    image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTMiIGhlaWdodD0iMTMiIHZpZXdCb3g9IjAgMCAxMyAxMyIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTMuMjUgNi41TDYuNSA5Ljc1TDkuNzUgNi41IiBzdHJva2U9IiM2NjY2NjYiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+);
                }
                QGroupBox::indicator:checked {
                    image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTMiIGhlaWdodD0iMTMiIHZpZXdCb3g9IjAgMCAxMyAxMyIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTYuNSA5Ljc1TDkuNzUgNi41TDYuNSA5Ljc1TDMuMjUgNi41IiBzdHJva2U9IiM2NjY2NjYiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+);
                }
            """)
        
        if hasattr(self, 'gen_advanced_collapsible'):
            self.gen_advanced_collapsible.toggle_button.setStyleSheet("""
                QToolButton { 
                    border: none; 
                    font-weight: bold; 
                    color: #000000; 
                    text-align: left;
                    background-color: #ffffff;
                    border: 2px solid #cccccc;
                    border-radius: 8px;
                    padding: 8px;
                } 
                QToolButton:checked { 
                    color: #0078d4; 
                }
            """)
        
        # Update Image Edit tab Advanced Parameters section for light theme
        if hasattr(self, 'advanced_collapsible'):
            self.advanced_collapsible.toggle_button.setStyleSheet("""
                QToolButton { 
                    border: none; 
                    font-weight: bold; 
                    color: #000000; 
                    text-align: left;
                    background-color: #ffffff;
                    border: 2px solid #cccccc;
                    border-radius: 8px;
                    padding: 8px;
                } 
                QToolButton:checked { 
                    color: #0078d4; 
                }
            """)
        
        if hasattr(self, 'auto_use_edited_checkbox'):
            self.auto_use_edited_checkbox.setStyleSheet("""
                QCheckBox {
                    color: #0078d4 !important;
                    font-size: 12px;
                    padding: 5px;
                    font-weight: bold;
                }
                QCheckBox::indicator {
                    width: 18px;
                    height: 18px;
                    border: 2px solid #cccccc;
                    border-radius: 4px;
                    background-color: #ffffff;
                }
                QCheckBox::indicator:checked {
                    background-color: #0078d4;
                    border-color: #0078d4;
                }
            """)
            
        # Apply tooltip styling for light theme
        self.setStyleSheet(self.styleSheet() + """
            QToolTip {
                background-color: #ffffff;
                color: #000000;
                border: 1px solid #cccccc;
                border-radius: 4px;
                padding: 6px 8px;
                font-size: 11px;
                font-weight: normal;
            }
        """)

    def update_generation_logo(self):
        """Set generation logo based on current theme and scale to a reasonable size."""
        try:
            from PySide2.QtGui import QPixmap
            if self.is_dark_theme:
                img_path = os.path.join('resources', '640x360Wizimage_Dark.png')
            else:
                img_path = os.path.join('resources', '640_360xWizimage_Light.png')

            pix = QPixmap(img_path)
            if not pix.isNull():
                # Scale to width of the left panel region, cap height
                target_width = 360
                target_height = 200
                scaled = pix.scaled(target_width, target_height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.gen_logo_label.setPixmap(scaled)
                self.gen_logo_label.setMinimumHeight(scaled.height())
            else:
                self.gen_logo_label.clear()
        except Exception:
            # Fail silently if image missing
            if hasattr(self, 'gen_logo_label'):
                self.gen_logo_label.clear()

    def apply_dark_theme(self):
        """Apply dark theme with white text"""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #1e1e1e;
                color: #ffffff;
                font-size: 12px;
            }
            QWidget {
                background-color: #1e1e1e;
                color: #ffffff;
                font-size: 12px;
            }
            QComboBox {
                background-color: #2d2d2d;
                color: #ffffff;
                border: 1px solid #404040;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox QAbstractItemView {
                background-color: #2d2d2d;
                color: #ffffff;
                selection-background-color: #0078d4;
                selection-color: #ffffff;
                font-size: 12px;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #404040;
                border-radius: 8px;
                margin-top: 1ex;
                padding-top: 10px;
                background-color: #2d2d2d;
                font-size: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
                color: #ffffff;
                font-size: 12px;
            }
            QLabel {
                color: #ffffff;
                background-color: transparent;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #3c3c3c;
                border: 2px solid #404040;
                border-radius: 6px;
                padding: 8px;
                color: #ffffff;
                font-size: 12px;
            }
            QLineEdit:focus {
                border-color: #0078d4;
            }
            QTextEdit {
                background-color: #3c3c3c;
                border: 2px solid #404040;
                border-radius: 6px;
                padding: 8px;
                color: #ffffff;
                font-size: 12px;
            }
            QTextEdit:focus {
                border-color: #0078d4;
            }
            QSpinBox, QDoubleSpinBox {
                background-color: #3c3c3c;
                border: 2px solid #404040;
                border-radius: 6px;
                padding: 6px;
                color: #ffffff;
                font-size: 12px;
            }
            QSpinBox:focus, QDoubleSpinBox:focus {
                border-color: #0078d4;
            }
            QComboBox {
                background-color: #3c3c3c;
                border: 2px solid #404040;
                border-radius: 6px;
                padding: 6px;
                color: #ffffff;
                font-size: 12px;
            }
            QComboBox:focus {
                border-color: #0078d4;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #ffffff;
                margin-right: 5px;
            }
            QPushButton {
                background-color: #0078d4;
                border: none;
                border-radius: 6px;
                padding: 10px 20px;
                color: #ffffff;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #106ebe;
            }
            QPushButton:pressed {
                background-color: #005a9e;
            }
            QPushButton:disabled {
                background-color: #404040;
                color: #808080;
            }
            QProgressBar {
                border: 2px solid #404040;
                border-radius: 6px;
                text-align: center;
                background-color: #3c3c3c;
                color: #ffffff;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #0078d4;
            }
            QCheckBox {
                color: #ffffff;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
                border: 2px solid #404040;
                border-radius: 4px;
                background-color: #3c3c3c;
            }
            QCheckBox::indicator:checked {
                background-color: #0078d4;
                border-color: #0078d4;
            }
            QTabWidget::pane {
                border: 1px solid #404040;
                background-color: #2d2d2d;
            }
            QTabBar::tab {
                background-color: #404040;
                color: #ffffff;
                padding: 12px 28px;
                margin-right: 3px;
                border-top-left-radius: 8px;
                border-top-right-radius: 8px;
                border: 1px solid #606060;
                font-weight: bold;
                font-size: 13px;
                min-width: 120px;
            }
            QTabBar::tab:selected {
                background-color: #0078d4;
                color: #ffffff;
                border-bottom: 3px solid #ffffff;
                border-left: 1px solid #0078d4;
                border-right: 1px solid #0078d4;
                border-top: 1px solid #0078d4;
                font-weight: bold;
            }
            QTabBar::tab:hover {
                background-color: #505050;
                color: #ffffff;
                border-color: #808080;
            }
            QMenuBar {
                background-color: #2d2d2d;
                color: #ffffff;
                border-bottom: 1px solid #404040;
                font-size: 12px;
            }
            QMenuBar::item {
                background-color: transparent;
                padding: 4px 8px;
                color: #ffffff;
            }
            QMenuBar::item:selected {
                background-color: #0078d4;
                color: #ffffff;
                border-radius: 4px;
            }
            QMenuBar::item:pressed {
                background-color: #106ebe;
                color: #ffffff;
            }
            QMenu {
                background-color: #2d2d2d;
                color: #ffffff;
                border: 1px solid #404040;
                border-radius: 4px;
                font-size: 12px;
            }
            QMenu::item {
                padding: 6px 20px;
                color: #ffffff;
            }
            QMenu::item:selected {
                background-color: #0078d4;
                color: #ffffff;
            }
            QMenu::separator {
                height: 1px;
                background-color: #404040;
                margin: 4px 8px;
            }
        """)
        # Re-apply sizing after theme change
        self.apply_emoji_scaling(18)
        self.apply_tab_font_size(14)
        self.enforce_tab_policies()
        self.apply_tab_styles(14, 32)
        self.ensure_overlay_badges_layout()
        # Ensure small10 elements persist
        try:
            self.setStyleSheet(self.styleSheet() + "\n#small10 { font-size: 12px; }")
        except Exception:
            pass
        
        # Update image view backgrounds to dark
        if hasattr(self, 'input_image_label'):
            self.input_image_label.setStyleSheet("""
                QLabel {
                    background-color: #2d2d2d;
                    border: 2px solid #404040;
                    border-radius: 8px;
                    color: #808080;
                }
            """)

        # Update generation logo for dark theme
        if hasattr(self, 'gen_logo_label'):
            self.update_generation_logo()
        if hasattr(self, 'image_label'):
            self.image_label.setStyleSheet("""
                QLabel {
                    background-color: #2d2d2d;
                    border: 2px solid #404040;
                    border-radius: 8px;
                    color: #808080;
                }
            """)
        if hasattr(self, 'gen_image_label'):
            self.gen_image_label.setStyleSheet("""
                QLabel {
                    background-color: #2d2d2d;
                    border: 2px solid #404040;
                    border-radius: 8px;
                    color: #808080;
                }
            """)
        
        # Update Image Settings and Advanced Parameters sections for dark theme
        if hasattr(self, 'gen_image_settings_group'):
            self.gen_image_settings_group.setStyleSheet("""
                QGroupBox {
                    font-weight: bold;
                    border: 2px solid #404040;
                    border-radius: 8px;
                    margin-top: 1ex;
                    padding-top: 8px;
                    padding-left: 8px;
                    padding-right: 8px;
                    padding-bottom: 8px;
                    background-color: #2d2d2d;
                }
                QGroupBox::title {
                    subcontrol-origin: margin;
                    left: 10px;
                    padding: 0 5px 0 5px;
                    color: #ffffff;
                }
                QGroupBox::indicator {
                    width: 13px;
                    height: 13px;
                }
                QGroupBox::indicator:unchecked {
                    image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTMiIGhlaWdodD0iMTMiIHZpZXdCb3g9IjAgMCAxMyAxMyIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTMuMjUgNi41TDYuNSA5Ljc1TDkuNzUgNi41IiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+);
                }
                QGroupBox::indicator:checked {
                    image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTMiIGhlaWdodD0iMTMiIHZpZXdCb3g9IjAgMCAxMyAxMyIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTYuNSA5Ljc1TDkuNzUgNi41TDYuNSA5Ljc1TDMuMjUgNi41IiBzdHJva2U9IiNmZmZmZmYiIHN0cm9rZS13aWR0aD0iMS41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KPC9zdmc+);
                }
            """)
        
        if hasattr(self, 'gen_advanced_collapsible'):
            self.gen_advanced_collapsible.toggle_button.setStyleSheet("""
                QToolButton { 
                    border: none; 
                    font-weight: bold; 
                    color: #ffffff; 
                    text-align: left;
                    background-color: #2d2d2d;
                    border: 2px solid #404040;
                    border-radius: 8px;
                    padding: 8px;
                } 
                QToolButton:checked { 
                    color: #0078d4; 
                }
            """)

        # Ensure Generation Parameters text inputs match dark theme (dark bg, light text)
        if hasattr(self, 'gen_prompt_input'):
            self.gen_prompt_input.setStyleSheet(
                """
                QTextEdit {
                    background-color: #1a1a1a;
                    border: 2px solid #404040;
                    border-radius: 5px;
                    padding: 8px;
                    color: #ffffff;
                    font-size: 12px;
                }
                QTextEdit:focus {
                    border-color: #0078d4;
                }
                """
            )
        if hasattr(self, 'gen_negative_prompt_input'):
            self.gen_negative_prompt_input.setStyleSheet(
                """
                QTextEdit {
                    background-color: #1a1a1a;
                    border: 2px solid #404040;
                    border-radius: 5px;
                    padding: 8px;
                    color: #ffffff;
                    font-size: 12px;
                }
                QTextEdit:focus {
                    border-color: #0078d4;
                }
                """
            )
        
        # Update Image Edit tab Advanced Parameters section for dark theme
        if hasattr(self, 'advanced_collapsible'):
            self.advanced_collapsible.toggle_button.setStyleSheet("""
                QToolButton { 
                    border: none; 
                    font-weight: bold; 
                    color: #ffffff; 
                    text-align: left;
                    background-color: #2d2d2d;
                    border: 2px solid #404040;
                    border-radius: 8px;
                    padding: 8px;
                } 
                QToolButton:checked { 
                    color: #0078d4; 
                }
            """)
            
        # Apply tooltip styling for dark theme
        self.setStyleSheet(self.styleSheet() + """
            QToolTip {
                background-color: #2d2d2d;
                color: #ffffff;
                border: 1px solid #404040;
                border-radius: 4px;
                padding: 6px 8px;
                font-size: 11px;
                font-weight: normal;
            }
        """)

    def toggle_theme(self):
        """Toggle between light and dark themes"""
        if self.is_dark_theme:
            self.apply_light_theme()
            self.is_dark_theme = False
            self.theme_toggle_btn.setText("🌙 Dark")
        else:
            self.apply_dark_theme()
            self.is_dark_theme = True
            self.theme_toggle_btn.setText("☀️ Light")

        # Ensure logo updates on toggle
        if hasattr(self, 'gen_logo_label'):
            self.update_generation_logo()


    def toggle_generated_image_usage(self, state):
        """Toggle using generated image as input for editing"""
        if state == Qt.Checked:
            if self.generated_image_data is not None:
                # Use the generated image data
                self.input_image_path = "generated_image"  # Special marker
                self.input_image_path_label.setText("Generated Image (from Generation Tab)")
                self.input_image_path_label.setStyleSheet("color: #17a2b8; font-weight: bold;")
                self.input_image_path_label.setToolTip("Using the image generated in the Generation tab")
                
                # Update the input image display
                self.update_input_image_display()
                
                # Disable other image selection methods
                self.select_image_btn.setEnabled(False)
                self.clear_image_btn.setEnabled(False)
                self.sample_image_btn.setEnabled(False)
                self.upload_hosting_btn.setEnabled(False)
            else:
                # No generated image available
                QMessageBox.information(self, "No Generated Image", 
                    "No image has been generated yet. Please generate an image in the 'Image Generate' tab first.")
                self.use_generated_image_checkbox.setChecked(False)
        else:
            # Unchecked - restore normal functionality
            self.input_image_path = None
            self.input_image_path_label.setText("No image selected")
            self.input_image_path_label.setStyleSheet("color: #808080; font-style: italic;")
            self.input_image_path_label.setToolTip("")
            
            # Clear the input image display
            self.input_image_label.setText("Select an input image to edit")
            
            # Re-enable other image selection methods
            self.select_image_btn.setEnabled(True)
            self.clear_image_btn.setEnabled(True)
            self.sample_image_btn.setEnabled(True)
            self.upload_hosting_btn.setEnabled(True)

    def handle_image_dropped(self, file_path: str) -> None:
        """Handle image dropped via drag and drop"""
        self.input_image_path = file_path
        self.input_image_path_label.setText(Path(file_path).name)
        self.input_image_path_label.setStyleSheet("font-style: normal;")
        # Update the input image display
        self.update_input_image_display()
        # Automatically upload to Google Drive
        self._auto_upload_input_image_to_google_drive()

    def select_input_image(self) -> None:
        """Select an input image file"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Input Image", "", "Image Files (*.png *.jpg *.jpeg *.bmp *.tiff)"
        )
        if file_path:
            self.input_image_path = file_path
            self.input_image_path_label.setText(Path(file_path).name)
            self.input_image_path_label.setStyleSheet("font-style: normal;")
            # Update the input image display
            self.update_input_image_display()
            # Automatically upload to Google Drive
            self._auto_upload_input_image_to_google_drive()

    def clear_input_image(self) -> None:
        """Clear the selected input image"""
        self.input_image_path = None
        self.input_image_path_label.setText("No image selected")
        self.input_image_path_label.setStyleSheet("color: #808080; font-style: italic;")
        # Clear the input image display
        self.input_image_label.setText("Select an input image to edit")

    def use_sample_image(self) -> None:
        """Use a sample image from RunPod for testing"""
        sample_url = "https://image.runpod.ai/asset/qwen/qwen-image-edit.png"
        self.input_image_path = sample_url
        self.input_image_path_label.setText("Sample Image (RunPod)")
        self.input_image_path_label.setStyleSheet("color: #17a2b8; font-style: normal;")
        self.input_image_path_label.setToolTip(sample_url)
        # Update the input image display
        self.update_input_image_display()

    def upload_to_hosting(self) -> None:
        """Upload a local image to Google Drive hosting service"""
        if not self.input_image_path or not os.path.exists(self.input_image_path):
            QMessageBox.warning(self, "No Image", "Please select a local image file first")
            return
            
        try:
            # Upload to Google Drive
            self.upload_to_google_drive()
            
        except Exception as e:
            QMessageBox.critical(self, "Upload Failed", f"Failed to upload image: {str(e)}")

    # Local server methods removed - using Google Drive instead

    def show_alternative_methods(self) -> None:
        """Show alternative methods for using local files"""
        methods_text = """
🔄 **Alternative Methods for Local Files**

Since the local server creation failed, here are other options:

**Option 1: Manual Upload to Free Hosting**
1. Go to https://imgur.com or https://imgbb.com
2. Upload your image
3. Copy the direct image URL
4. Paste it in the endpoint field

**Option 2: Use Sample Image**
- Click "🧪 Sample Image" to test the API
- Perfect for learning how to use the tool

**Option 3: External Image URLs**
- Use any image URL from the internet
- Make sure it's publicly accessible

**Option 4: Contact Support**
- The local server feature may need debugging
- Check your firewall/antivirus settings

Would you like me to help you with any of these methods?
        """
        
        msg_box = QMessageBox(self)
        # Alternative methods removed - using Google Drive instead

    def create_menu_bar(self):
        """Create the application menu bar"""
        menubar = self.menuBar()
        # Ensure menu bar emoji and text size are doubled
        menubar.setStyleSheet((menubar.styleSheet() or "") + "QMenuBar, QMenu, QMenu::item { font-size: 14px; }")
        
        # File menu
        file_menu = menubar.addMenu('📁 File')
        
        # README action
        readme_action = file_menu.addAction('📖 Start Guide')
        readme_action.triggered.connect(self.show_readme)
        
        # Settings menu
        settings_menu = menubar.addMenu('⚙️ Settings')
        
        # Google Drive setup action
        google_drive_action = settings_menu.addAction('🔧 Google Drive Setup')
        google_drive_action.triggered.connect(self.show_google_drive_setup)
        
        # Save directory action
        save_dir_action = settings_menu.addAction('📂 Choose Save Directory')
        save_dir_action.triggered.connect(self.choose_save_directory)
        
        # Fallback URLs management action
        fallback_urls_action = settings_menu.addAction('🔗 Manage Fallback URLs')
        fallback_urls_action.triggered.connect(self.show_fallback_urls_dialog)
        
        # Credits menu
        credits_menu = menubar.addMenu('💳 Credits')
        
        # Buy credits action
        buy_credits_action = credits_menu.addAction('🛒 Buy Credits')
        buy_credits_action.triggered.connect(self.show_credit_purchase_dialog)
        
        # View balance action
        view_balance_action = credits_menu.addAction('💰 View Balance')
        view_balance_action.triggered.connect(self.show_credit_balance)
        
        # Help menu
        help_menu = menubar.addMenu('❓ Help')
        
        # About action
        about_action = help_menu.addAction('ℹ️ About')
        about_action.triggered.connect(self.show_about)
        
        # Donate action
        donate_action = help_menu.addAction('💝 Donate')
        donate_action.triggered.connect(self.show_donate)
        
        # Help Documentation action
        help_docs_action = help_menu.addAction('📚 Help Documentation')
        help_docs_action.triggered.connect(self.show_help_docs)
    
    def show_readme(self):
        """Show README documentation"""
        try:
            # Try to open README.md if it exists
            if os.path.exists("README.rtf"):
                # Open the RTF in WordPad (Windows) or default handler otherwise
                try:
                    if platform.system() == "Windows":
                        try:
                            # Prefer WordPad explicitly
                            subprocess.run(["write", "README.rtf"], check=False)
                        except Exception:
                            # Fallback to default associated editor
                            os.startfile("README.rtf")
                    elif platform.system() == "Darwin":
                        subprocess.run(["open", "README.rtf"], check=False)
                    else:
                        subprocess.run(["xdg-open", "README.rtf"], check=False)
                except Exception as e:
                    QMessageBox.warning(self, "Error", f"Could not open README.rtf: {e}")
            else:
                # Show README content in a dialog
                readme_content = """
🎨 VisionForge v1.1 - AI Image Editor & Generator

FEATURES:
• Image Generation using state-of-the-art Image Generation AI - via VisionForge API 
• Image Editing using state-of-the-art Image Edit AI - via VisionForge API 
• Credit-based monetization system
• Google Drive integration for image hosting
• Secure payment processing with Stripe

QUICK START:
1. Configure VisionForge API endpoint and key
2. Set up Google Drive integration (optional)
3. Generate or edit images using AI models
4. Purchase credits for extended usage

SETUP:
• VisionForge Configuration: Enter your API endpoint and key
• Google Drive Setup: Configure secure cloud storage
• Payment System: Buy credits for image processing

For detailed instructions, see the complete README.md file.
                """
                QMessageBox.information(self, "README - VisionForge v1.1", readme_content)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not open README: {e}")
    
    def show_google_drive_setup(self):
        """Show Google Drive setup dialog"""
        self._show_google_drive_setup_dialog()
    
    def show_about(self):
        """Show about dialog"""
        msgBox = QMessageBox()
        msgBox.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))
        msgBox.setWindowTitle("VisionForge v1.1")
        msgBox.setText('<br />Created by: Andre\' L. Dickinson_  September 20, 2025, ver_1.1 <br />Copyright (C) C:\\code>_Studio <br /><br /> All Rights Reserved protected by trademark and other pending or existing intellectual property rights in the United States and other countries/regions<br /><br /> Proprietary and confidential Written by Andre\' L.  Dickinson <br /><br />     <a href="mailto: saraintelai@gmail.com">E-Mail</a><br /> ')
        msgBox.exec_()

    def show_donate(self):
        """Show donate dialog"""
        msgBox = QMessageBox()
        msgBox.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))
        msgBox.setWindowTitle("VisionForge Assistant v1.1")
        msgBox.setText('Feel free to donate whatever you think it worth to you, and your computing productivity.<br /><br />If you like VisionForge, found it useful, it saved you time or it helped you with your "visual content creation" & "creative endeavors", a donation would be very welcome. Donating using PayPal shows me you appreciate my work and encourages ongoing development: <br /><br /><a href="https://paypal.me/AndreDickinson?locale.x=en_US">Donate</a>  I would like to support further development of this project <br /><br /> Cash app: $anykeyad <br /> ')
        msgBox.exec_()  # Display the message box directly

        # Open the donation link in the default web browser
        link = "https://paypal.me/AndreDickinson?locale.x=en_US"
        QApplication.desktop().openUrl(QUrl(link))

    def show_help_docs(self):
        """Show help documentation"""
        try:
            import subprocess
            import platform
            
            # Try to open help docs from resources directory first, then fallback to current directory
            html_path = os.path.join('resources', 'VisionForge_helpdocs.html')
            rtf_path = os.path.join('resources', 'VisionForge_helpdocs.rtf')
            txt_path = os.path.join('resources', 'VisionForge_helpdocs.txt')
            
            # Determine which file to open and how to open it (prefer HTML for better compatibility)
            file_to_open = None
            if os.path.exists(html_path):
                file_to_open = html_path
            elif os.path.exists(rtf_path):
                file_to_open = rtf_path
            elif os.path.exists(txt_path):
                file_to_open = txt_path
            elif os.path.exists('VisionForge_helpdocs.html'):
                file_to_open = 'VisionForge_helpdocs.html'
            elif os.path.exists('VisionForge_helpdocs.rtf'):
                file_to_open = 'VisionForge_helpdocs.rtf'
            elif os.path.exists('VisionForge_helpdocs.txt'):
                file_to_open = 'VisionForge_helpdocs.txt'
            
            if file_to_open:
                # Try different methods to open the file based on the operating system
                system = platform.system()
                if system == "Windows":
                    try:
                        # Try os.startfile first
                        os.startfile(file_to_open)
                    except OSError:
                        try:
                            # Fallback: try specific applications based on file type
                            if file_to_open.endswith('.html'):
                                # Try to open HTML with default browser
                                subprocess.run(['start', file_to_open], shell=True, check=False)
                            elif file_to_open.endswith('.txt'):
                                subprocess.run(['notepad', file_to_open], check=False)
                            elif file_to_open.endswith('.rtf'):
                                subprocess.run(['write', file_to_open], check=False)
                            else:
                                # Generic fallback
                                subprocess.run(['start', file_to_open], shell=True, check=False)
                        except Exception:
                            # Final fallback: try to open with default text editor
                            if file_to_open.endswith('.html'):
                                subprocess.run(['start', file_to_open], shell=True, check=False)
                            else:
                                subprocess.run(['notepad', file_to_open], check=False)
                elif system == "Darwin":  # macOS
                    subprocess.run(['open', file_to_open], check=False)
                else:  # Linux and others
                    subprocess.run(['xdg-open', file_to_open], check=False)
            else:
                QMessageBox.information(self, "Help Documentation", 
                    "Help documentation files not found.\n\n"
                    "Please ensure VisionForge_helpdocs.rtf or VisionForge_helpdocs.txt "
                    "is in the resources directory or application directory.")
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not open help documentation: {str(e)}")

    def closeEvent(self, event) -> None:
        """Handle application close event"""
        # Clean up audio recorders
        if hasattr(self, 'prompt_audio_recorder'):
            self.prompt_audio_recorder.cleanup()
        if hasattr(self, 'gen_prompt_audio_recorder'):
            self.gen_prompt_audio_recorder.cleanup()
        
        event.accept()

    def setup_google_drive(self) -> None:
        """Setup secure Google Drive integration with encrypted configuration"""
        try:
            from secure_google_drive_config import SecureGoogleDriveConfig
            self.google_drive_config = SecureGoogleDriveConfig()
            
            if not self.google_drive_config.is_configured():
                print("⚠️ Secure Google Drive not configured. Users can set it up via Settings menu.")
            else:
                print("🔒 Secure Google Drive configured and ready")
                
        except ImportError:
            print("⚠️ Secure Google Drive configuration module not available")
            self.google_drive_config = None

    def upload_to_google_drive(self) -> None:
        """Upload image to Google Drive and get public URL"""
        if not self.input_image_path or not os.path.exists(self.input_image_path):
            QMessageBox.warning(self, "No Image", "Please select a local image file first")
            return
        
        # Check if Google Drive is configured
        if not hasattr(self, 'google_drive_config') or not self.google_drive_config or not self.google_drive_config.is_configured():
            self._show_google_drive_setup_dialog()
            return
        
        try:
            # Start the actual upload process
            self._perform_google_drive_upload()
            
        except Exception as e:
            # Show error message with setup option
            self._show_google_drive_error(str(e))

    def _auto_upload_input_image_to_google_drive(self) -> None:
        """Automatically upload input image to Google Drive when selected"""
        if not self.input_image_path or self.input_image_path.startswith(('http://', 'https://')):
            # Skip if no image or already a URL
            return
        
        # Check if Google Drive is configured
        if not hasattr(self, 'google_drive_config') or not self.google_drive_config or not self.google_drive_config.is_configured():
            # Silently skip if Google Drive is not configured
            logging.info("Google Drive not configured, skipping auto-upload")
            return
        
        try:
            # Update status to show upload in progress
            self.update_status("🔄 Auto-uploading image to Google Drive...", "⏳")
            
            # Backup original path
            self._original_input_image_path = self.input_image_path
            logging.info(f"Auto-uploading local file to Google Drive: {self.input_image_path}")
            
            # Perform the upload
            self._perform_google_drive_upload_for_local_file()
            
            # Update status to show success
            self.update_status("✅ Image automatically uploaded to Google Drive", "☁️")
            
            logging.info(f"Input image automatically uploaded to Google Drive: {self.input_image_path}")
            
        except Exception as e:
            # Log error but don't show popup for auto-upload
            logging.warning(f"Auto-upload to Google Drive failed: {str(e)}")
            # Reset to original path if upload failed
            if hasattr(self, '_original_input_image_path'):
                self.input_image_path = self._original_input_image_path
    
    def _show_google_drive_setup_dialog(self):
        """Show comprehensive Google Drive setup dialog"""
        try:
            # Try secure setup dialog first (as in Copy (5))
            from secure_google_drive_setup_dialog import SecureGoogleDriveSetupDialog
            dialog = SecureGoogleDriveSetupDialog(self)
            dialog.exec_()
            
            # Refresh configuration after dialog closes
            if hasattr(self, 'google_drive_config'):
                from secure_google_drive_config import SecureGoogleDriveConfig
                self.google_drive_config = SecureGoogleDriveConfig()
        except ImportError:
            try:
                # Fallback to comprehensive setup dialog
                from comprehensive_google_drive_setup import ComprehensiveGoogleDriveSetup
                dialog = ComprehensiveGoogleDriveSetup(self)
                dialog.exec_()
            except ImportError:
                # Final fallback to detailed message box
                self._show_detailed_setup_instructions()
    
    def _show_detailed_setup_instructions(self):
        """Show detailed setup instructions in a message box"""
        detailed_instructions = """
🔒 COMPLETE GOOGLE DRIVE SETUP INSTRUCTIONS

STEP 1: Create Google Cloud Project
• Go to: https://console.cloud.google.com/
• Sign in with your Google account
• Click "New Project" or select existing
• Name: "VisionForge-Secure"
• Click "Create"

STEP 2: Enable Google Drive API
• Go to "APIs & Services" → "Library"
• Search for "Google Drive API"
• Click "Enable"

STEP 3: Create OAuth 2.0 Credentials
• Go to "APIs & Services" → "Credentials"
• Click "Create Credentials" → "OAuth 2.0 Client IDs"
• Application type: "Desktop application"
• Name: "VisionForge-Secure"
• Click "Create"

STEP 4: Download Credentials
• Click download button (⬇️) next to your OAuth client
• Save as "client_secrets.json"
• Place in same folder as VisionForge.exe

STEP 5: Create Google Drive Folder
• Go to: https://drive.google.com/
• Create new folder: "VisionForge Images"
• Right-click folder → "Get link"
• Copy the folder URL

STEP 6: Configure VisionForge
• Run VisionForge.exe
• Go to Settings → Google Drive Setup
• Enter your folder URL
• Upload client_secrets.json (will be encrypted)
• Click "Save Secure Configuration"
• DELETE original client_secrets.json file
• Test connection

🔐 SECURITY: All credentials encrypted with AES-256
📁 Files created: secure_google_drive.dat, secure_google_creds.dat, google_drive_salt.dat
        """
        
        msg = QMessageBox(self)
        msg.setWindowTitle("🔒 Complete Google Drive Setup Instructions")
        
        # Set window icon
        icon_path = os.path.join('resources', 'JustMe_Boc_Man_.ico')
        if os.path.exists(icon_path):
            msg.setWindowIcon(QIcon(icon_path))
        else:
            # Try alternative paths
            alt_paths = [
                os.path.join('..', 'resources', 'JustMe_Boc_Man_.ico'),
                os.path.join(os.path.dirname(__file__), 'resources', 'JustMe_Boc_Man_.ico'),
                'JustMe_Boc_Man_.ico'
            ]
            for alt_path in alt_paths:
                if os.path.exists(alt_path):
                    msg.setWindowIcon(QIcon(alt_path))
                    break
        
        msg.setText("Detailed Setup Instructions")
        msg.setInformativeText(detailed_instructions)
        msg.setDetailedText("""
TROUBLESHOOTING:
• SSL errors: Run fix_certificate_issue.bat
• API not enabled: Check Google Cloud Console
• Wrong app type: Use "Desktop application"
• Invalid URL: Copy complete Google Drive folder URL
• Auth failed: Check internet connection

SECURITY FEATURES:
• AES-256 encryption for all credentials
• Machine-specific encryption keys
• No plain text storage
• Automatic cleanup of temporary files
• Compiled modules protect source code
        """)
        msg.setIcon(QMessageBox.Information)
        msg.exec_()
    
    def _show_google_drive_error(self, error_message):
        """Show Google Drive error with setup option"""
        msg = QMessageBox(self)
        msg.setWindowTitle("❌ Google Drive Upload Failed")
        
        # Set window icon
        icon_path = os.path.join('resources', 'JustMe_Boc_Man_.ico')
        if os.path.exists(icon_path):
            msg.setWindowIcon(QIcon(icon_path))
        else:
            # Try alternative paths
            alt_paths = [
                os.path.join('..', 'resources', 'JustMe_Boc_Man_.ico'),
                os.path.join(os.path.dirname(__file__), 'resources', 'JustMe_Boc_Man_.ico'),
                'JustMe_Boc_Man_.ico'
            ]
            for alt_path in alt_paths:
                if os.path.exists(alt_path):
                    msg.setWindowIcon(QIcon(alt_path))
                    break
        
        msg.setIcon(QMessageBox.Critical)
        msg.setText("**Upload failed!**")
        msg.setInformativeText(
            f"**Error**: {error_message}\n\n"
            f"**Troubleshooting**:\n"
            f"1. Check your internet connection\n"
            f"2. Verify Google Drive credentials are correct\n"
            f"3. Ensure the folder is accessible\n"
            f"4. Try uploading a smaller image\n\n"
            f"**Alternative**:\n"
            f"Use the sample image for testing"
        )
        
        setup_btn = msg.addButton("🔧 Setup Google Drive", QMessageBox.ActionRole)
        ok_btn = msg.addButton("OK", QMessageBox.AcceptRole)
        
        msg.exec_()
        
        if msg.clickedButton() == setup_btn:
            self._show_google_drive_setup_dialog()
    
    def _debug_google_drive_config(self):
        """Debug Google Drive configuration"""
        try:
            print("🔍 Debugging Google Drive Configuration")
            print("=" * 50)
            
            # Check if config exists
            if hasattr(self, 'google_drive_config') and self.google_drive_config:
                print(f"✅ Google Drive config object exists")
                print(f"📁 Folder URL: {self.google_drive_config.get_folder_url()}")
                print(f"🔐 Is configured: {self.google_drive_config.is_configured()}")
                
                # Try to get credentials
                try:
                    creds = self.google_drive_config.get_client_secrets()
                    print(f"🔑 Credentials available: {bool(creds)}")
                except Exception as e:
                    print(f"❌ Credentials error: {e}")
            else:
                print("❌ Google Drive config object not found")
            
            # Check for mycreds.txt
            if os.path.exists("mycreds.txt"):
                print("✅ mycreds.txt file exists")
            else:
                print("❌ mycreds.txt file not found")
            
            # Check for client_secrets.json
            if os.path.exists("client_secrets.json"):
                print("✅ client_secrets.json file exists")
            else:
                print("❌ client_secrets.json file not found")
                
        except Exception as e:
            print(f"❌ Debug error: {e}")

    
    def _perform_google_drive_upload(self) -> None:
        """Perform the actual Google Drive upload using secure configuration"""
        try:
            # Debug configuration
            self._debug_google_drive_config()
            
            # Get encrypted client secrets (as in Copy (5))
            client_secrets = self.google_drive_config.get_client_secrets()
            if not client_secrets:
                raise Exception("No encrypted credentials found. Please configure Google Drive first.")
            
            # Create temporary client_secrets.json for pydrive
            temp_secrets_file = "client_secrets.json"
            with open(temp_secrets_file, 'w') as f:
                json.dump(client_secrets, f, indent=2)
            
            try:
                # Initialize Google Drive authentication
                gauth = GoogleAuth()
                
                # Try to load saved client credentials
                gauth.LoadCredentialsFile("mycreds.txt")
                
                if gauth.credentials is None:
                    # Authenticate if they're not there
                    gauth.LocalWebserverAuth()
                elif gauth.access_token_expired:
                    # Refresh them if expired
                    gauth.Refresh()
                else:
                    # Initialize the saved creds
                    gauth.Authorize()
                
                # Save the current credentials to a file
                gauth.SaveCredentialsFile("mycreds.txt")
                
                # Create the drive service
                drive = GoogleDrive(gauth)
                
                # Extract folder ID from the URL
                folder_id = self._extract_folder_id_from_url(self.google_drive_config.get_folder_url())
            finally:
                # Clean up temporary file
                if os.path.exists(temp_secrets_file):
                    os.remove(temp_secrets_file)
            
            # Upload the image
            gfile = drive.CreateFile({
                'title': os.path.basename(self.input_image_path),
                'parents': [{'id': folder_id}]
            })
            
            # Set the file content
            gfile.SetContentFile(self.input_image_path)
            
            # Upload the file
            gfile.Upload()
            
            # Make the file publicly accessible
            gfile.InsertPermission({
                'type': 'anyone',
                'role': 'reader'
            })
            
            # Get the public URL
            public_url = f"https://drive.google.com/uc?id={gfile['id']}"
            
            # Update the input image path to use the uploaded image
            self.input_image_path = public_url
            self.input_image_path_label.setText(f"Google Drive: {os.path.basename(self.input_image_path)}")
            self.input_image_path_label.setStyleSheet("color: #28a745; font-weight: bold;")
            
            # Show success message
            success_dialog = QMessageBox(self)
            success_dialog.setWindowTitle("✅ Upload Complete!")
            success_dialog.setText(f"""
✅ **Image uploaded successfully!**

📁 **File**: {gfile['title']}
🔗 **Public URL**: {public_url}
📍 **Location**: Your Google Drive folder

🎯 **Ready for Qwen API**: The image is now publicly accessible and can be used with the Qwen-Image-Edit model!
            """)
            success_dialog.setStandardButtons(QMessageBox.Ok)
            success_dialog.setModal(False)
            success_dialog.show()
            
            # Auto-close after 8 seconds
            QTimer.singleShot(8000, success_dialog.close)
            
            logging.info(f"Successfully uploaded {self.input_image_path} to Google Drive: {public_url}")
            
        except Exception as e:
            logging.error(f"Google Drive upload failed: {e}")
            
            # Show error message
            error_dialog = QMessageBox(self)
            error_dialog.setWindowTitle("❌ Upload Failed")
            error_dialog.setText(f"""
❌ **Upload failed!**

**Error**: {str(e)}

**Troubleshooting**:
1. Check your internet connection
2. Verify Google Drive credentials are correct
3. Ensure the folder is accessible
4. Try uploading a smaller image

**Alternative**: Use the sample image for testing
            """)
            error_dialog.setStandardButtons(QMessageBox.Ok)
            error_dialog.setIcon(QMessageBox.Critical)
            error_dialog.setModal(False)
            error_dialog.show()
            
            # Auto-close after 10 seconds
            QTimer.singleShot(10000, error_dialog.close)
    
    def _extract_folder_id_from_url(self, url: str) -> str:
        """Extract folder ID from Google Drive URL with multiple format support"""
        import re
        
        if not url or not isinstance(url, str):
            raise Exception("Invalid Google Drive URL provided")
        
        # Clean the URL
        url = url.strip()
        
        # Try different URL patterns
        patterns = [
            r'/folders/([a-zA-Z0-9_-]+)',  # Standard format
            r'folders/([a-zA-Z0-9_-]+)',   # Without leading slash
            r'id=([a-zA-Z0-9_-]+)',        # ID parameter format
            r'/([a-zA-Z0-9_-]{20,})',      # Long alphanumeric string
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                folder_id = match.group(1)
                # Validate folder ID (should be at least 20 characters)
                if len(folder_id) >= 20:
                    return folder_id
        
        # If no pattern matches, try to extract any long alphanumeric string
        match = re.search(r'([a-zA-Z0-9_-]{20,})', url)
        if match:
            return match.group(1)
        
        # Provide helpful error message
        raise Exception(f"Could not extract folder ID from Google Drive URL: {url}\n\n"
                       f"Please ensure your URL looks like one of these formats:\n"
                       f"• https://drive.google.com/drive/folders/1s9Jufdw8WYWsmd4WY6uaIM69OcoXjSTn\n"
                       f"• https://drive.google.com/drive/folders/1s9Jufdw8WYWsmd4WY6uaIM69OcoXjSTn?usp=sharing\n"
                       f"• https://drive.google.com/drive/folders/1s9Jufdw8WYWsmd4WY6uaIM69OcoXjSTn?usp=drive_link")

    def _perform_google_drive_upload_for_generated_image(self) -> None:
        """Upload generated image to Google Drive for editing"""
        try:
            # Get encrypted client secrets (as in Copy (5))
            client_secrets = self.google_drive_config.get_client_secrets()
            if not client_secrets:
                raise Exception("No encrypted credentials found. Please configure Google Drive first.")
            
            # Create temporary client_secrets.json for pydrive
            temp_secrets_file = "client_secrets.json"
            with open(temp_secrets_file, 'w') as f:
                json.dump(client_secrets, f, indent=2)
            
            try:
                # Initialize Google Drive authentication
                gauth = GoogleAuth()
                
                # Try to load saved client credentials
                gauth.LoadCredentialsFile("mycreds.txt")
                
                if gauth.credentials is None:
                    # Authenticate if they're not there
                    gauth.LocalWebserverAuth()
                elif gauth.access_token_expired:
                    # Refresh them if expired
                    gauth.Refresh()
                else:
                    # Initialize the saved creds
                    gauth.Authorize()
                
                # Save the current credentials to a file
                gauth.SaveCredentialsFile("mycreds.txt")
                
                # Create the drive service
                drive = GoogleDrive(gauth)
                
                # Extract folder ID from the URL
                folder_id = self._extract_folder_id_from_url(self.google_drive_config.get_folder_url())
            finally:
                # Clean up temporary file
                if os.path.exists(temp_secrets_file):
                    os.remove(temp_secrets_file)
            
            # Upload the image
            gfile = drive.CreateFile({
                'title': f"generated_image_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png",
                'parents': [{'id': folder_id}]
            })
            
            # Set the file content
            gfile.SetContentFile(self.input_image_path)
            
            # Upload the file
            gfile.Upload()
            
            # Make the file publicly accessible
            gfile.InsertPermission({
                'type': 'anyone',
                'role': 'reader'
            })
            
            # Get the public URL
            public_url = f"https://drive.google.com/uc?id={gfile['id']}"
            
            # Update the input image path to use the uploaded image
            self.input_image_path = public_url
            self.input_image_path_label.setText(f"Generated Image (Google Drive)")
            self.input_image_path_label.setStyleSheet("color: #17a2b8; font-weight: bold;")
            
            logging.info(f"Successfully uploaded generated image to Google Drive: {public_url}")
            
        except Exception as e:
            logging.error(f"Google Drive upload failed for generated image: {e}")
            raise

    def _perform_google_drive_upload_for_local_file(self) -> None:
        """Upload local file to Google Drive for editing"""
        try:
            # Get encrypted client secrets (as in Copy (5))
            client_secrets = self.google_drive_config.get_client_secrets()
            if not client_secrets:
                raise Exception("No encrypted credentials found. Please configure Google Drive first.")
            
            # Create temporary client_secrets.json for pydrive
            temp_secrets_file = "client_secrets.json"
            with open(temp_secrets_file, 'w') as f:
                json.dump(client_secrets, f, indent=2)
            
            try:
                # Initialize Google Drive authentication
                gauth = GoogleAuth()
                
                # Try to load saved client credentials
                gauth.LoadCredentialsFile("mycreds.txt")
                
                if gauth.credentials is None:
                    # Authenticate if they're not there
                    gauth.LocalWebserverAuth()
                elif gauth.access_token_expired:
                    # Refresh them if expired
                    gauth.Refresh()
                else:
                    # Initialize the saved creds
                    gauth.Authorize()
                
                # Save the current credentials to a file
                gauth.SaveCredentialsFile("mycreds.txt")
                
                # Create the drive service
                drive = GoogleDrive(gauth)
                
                # Extract folder ID from the URL
                folder_id = self._extract_folder_id_from_url(self.google_drive_config.get_folder_url())
            finally:
                # Clean up temporary file
                if os.path.exists(temp_secrets_file):
                    os.remove(temp_secrets_file)
            
            # Get file extension
            file_ext = os.path.splitext(self.input_image_path)[1]
            
            # Upload the local file
            gfile = drive.CreateFile({
                'title': f"local_image_{datetime.now().strftime('%Y%m%d_%H%M%S')}{file_ext}",
                'parents': [{'id': folder_id}]
            })
            
            # Set the file content
            gfile.SetContentFile(self.input_image_path)
            
            # Upload the file
            gfile.Upload()
            
            # Make the file publicly accessible
            gfile.InsertPermission({
                'type': 'anyone',
                'role': 'reader'
            })
            
            # Get the public URL
            public_url = f"https://drive.google.com/uc?id={gfile['id']}"
            
            # Update the input image path to use the uploaded image
            self.input_image_path = public_url
            self.input_image_path_label.setText(f"Google Drive: {os.path.basename(self.input_image_path)}")
            self.input_image_path_label.setStyleSheet("color: #28a745; font-weight: bold;")
            
            logging.info(f"Successfully uploaded local file to Google Drive: {public_url}")
            
            # Verify the upload was successful
            if not self.input_image_path.startswith(('http://', 'https://')):
                raise Exception("Upload completed but input_image_path was not updated to URL")
            
        except Exception as e:
            logging.error(f"Google Drive upload failed for local file: {e}")
            # Reset input_image_path to original local path on failure
            if hasattr(self, '_original_input_image_path'):
                self.input_image_path = self._original_input_image_path
            raise

    def _perform_google_drive_upload_for_edited_image(self) -> None:
        """Upload edited image to Google Drive for next edit"""
        try:
            # Get encrypted client secrets (as in Copy (5))
            client_secrets = self.google_drive_config.get_client_secrets()
            if not client_secrets:
                raise Exception("No encrypted credentials found. Please configure Google Drive first.")
            
            # Create temporary client_secrets.json for pydrive
            temp_secrets_file = "client_secrets.json"
            with open(temp_secrets_file, 'w') as f:
                json.dump(client_secrets, f, indent=2)
            
            try:
                # Initialize Google Drive authentication
                gauth = GoogleAuth()
                
                # Try to load saved client credentials
                gauth.LoadCredentialsFile("mycreds.txt")
                
                if gauth.credentials is None:
                    # Authenticate if they're not there
                    gauth.LocalWebserverAuth()
                elif gauth.access_token_expired:
                    # Refresh them if expired
                    gauth.Refresh()
                else:
                    # Initialize the saved creds
                    gauth.Authorize()
                
                # Save the current credentials to a file
                gauth.SaveCredentialsFile("mycreds.txt")
                
                # Create the drive service
                drive = GoogleDrive(gauth)
                
                # Extract folder ID from the URL
                folder_id = self._extract_folder_id_from_url(self.google_drive_config.get_folder_url())
            finally:
                # Clean up temporary file
                if os.path.exists(temp_secrets_file):
                    os.remove(temp_secrets_file)
            
            # Upload the image
            gfile = drive.CreateFile({
                'title': f"edited_image_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png",
                'parents': [{'id': folder_id}]
            })
            
            # Set the file content
            gfile.SetContentFile(self.input_image_path)
            
            # Upload the file
            gfile.Upload()
            
            # Make the file publicly accessible
            gfile.InsertPermission({
                'type': 'anyone',
                'role': 'reader'
            })
            
            # Get the public URL
            public_url = f"https://drive.google.com/uc?id={gfile['id']}"
            
            # Update the input image path to use the uploaded image
            self.input_image_path = public_url
            self.input_image_path_label.setText("Edited Image (Auto-Applied)")
            self.input_image_path_label.setStyleSheet("color: #17a2b8; font-weight: bold;")
            self.input_image_path_label.setToolTip("Using the automatically applied edited image from Google Drive")
            
            logging.info(f"Successfully uploaded edited image to Google Drive: {public_url}")
            
        except Exception as e:
            logging.error(f"Google Drive upload failed for edited image: {e}")
            raise

    def update_input_image_display(self):
        """Update the input image display with the current image"""
        if not self.input_image_path:
            self.input_image_label.setText("Drag & drop an image here or click to select")
            return
            
        try:
            if self.input_image_path == "generated_image":
                # It's the generated image from the generation tab
                if self.generated_image_data is not None:
                    pixmap = QPixmap()
                    pixmap.loadFromData(self.generated_image_data)
                    
                    if not pixmap.isNull():
                        # Scale the image to fit the label while maintaining aspect ratio
                        scaled_pixmap = pixmap.scaled(
                            self.input_image_label.size(), 
                            Qt.KeepAspectRatio, 
                            Qt.SmoothTransformation
                        )
                        self.input_image_label.setPixmap(scaled_pixmap)
                        self.input_image_label.setText("")  # Clear text when image is displayed
                        self.input_image_label.setToolTip("Click to open in default viewer")
                    else:
                        self.input_image_label.setText("Failed to load generated image")
                else:
                    self.input_image_label.setText("No generated image available")
            elif self.input_image_path.startswith(('http://', 'https://')):
                # It's an external URL, download the image
                import requests
                response = requests.get(self.input_image_path, timeout=10)
                response.raise_for_status()
                
                # Convert to QPixmap
                pixmap = QPixmap()
                pixmap.loadFromData(response.content)
                
                if not pixmap.isNull():
                    # Scale the image to fit the label while maintaining aspect ratio
                    scaled_pixmap = pixmap.scaled(
                        self.input_image_label.size(), 
                        Qt.KeepAspectRatio, 
                        Qt.SmoothTransformation
                    )
                    self.input_image_label.setPixmap(scaled_pixmap)
                    self.input_image_label.setText("")  # Clear text when image is displayed
                    self.input_image_label.setToolTip(f"Click to open in default viewer\n{self.input_image_path}")
                else:
                    self.input_image_label.setText("Failed to load image from URL")
            elif os.path.exists(self.input_image_path):
                # It's a local file - use the custom set_image method
                self.input_image_label.set_image(self.input_image_path)
            else:
                self.input_image_label.setText("Image file not found")
        except Exception as e:
            self.input_image_label.setText(f"Error loading image: {str(e)}")

    def test_runpod_connection(self) -> None:
        """Test the connection to gateway (forced)"""
        endpoint_url = "https://api.runpod.ai/v2/qwen-image-t2i/run"
        api_key = self.gen_api_key_input.text().strip()
        
        if not api_key:
            QMessageBox.warning(self, "Configuration", "Please enter your Gateway API key in the Generation tab")
            return
        
        try:
            client = QwenImageEditClient(endpoint_url, api_key)
            result = client.test_connection()
            
            if result.get("status") == "success":
                message = result.get('message', 'Successfully connected!')
                gateway_url = result.get('gateway_url', 'Unknown')
                
                # Show different message if using fallback
                if "fallback" in message.lower():
                    QMessageBox.information(self, "Connection Test", 
                        f"✅ {message}\n\nUsing fallback gateway: {gateway_url}")
                else:
                    QMessageBox.information(self, "Connection Test", 
                        f"✅ {message}")
            else:
                QMessageBox.warning(self, "Connection Test", 
                    f"⚠️ {result.get('message', 'Unexpected response format')}")
        except Exception as e:
            QMessageBox.critical(self, "Connection Test", f"❌ Failed to connect: {str(e)}")

    def edit_image(self) -> None:
        prompt = self.prompt_input.toPlainText().strip()
        if not prompt:
            QMessageBox.warning(self, "Warning", "Please enter an edit prompt")
            return

        if not self.input_image_path:
            QMessageBox.warning(self, "Input Required", "Please select an input image")
            return

        # Check if user has enough credits before starting (but don't deduct yet)
        # Get current credit balance from gateway
        gateway_credits = self.get_gateway_credit_balance()
        if gateway_credits < 1:
            self.show_credit_purchase_dialog()
            return

        # Handle image upload cases - need to upload to Google Drive first
        if self.input_image_path == "generated_image":
            if self.generated_image_data is None:
                QMessageBox.warning(self, "No Generated Image", "No generated image available. Please generate an image first.")
                return
            
            # Save generated image temporarily and upload to Google Drive
            try:
                import tempfile
                with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as temp_file:
                    temp_file.write(self.generated_image_data)
                    temp_path = temp_file.name
                
                # Upload to Google Drive
                self.input_image_path = temp_path
                self._perform_google_drive_upload_for_generated_image()
                
                # Clean up temp file
                os.unlink(temp_path)
                
            except Exception as e:
                QMessageBox.critical(self, "Upload Failed", f"Failed to upload generated image to Google Drive: {str(e)}")
                return
        elif self.input_image_path and not self.input_image_path.startswith(('http://', 'https://')):
            # Local file selected - need to upload to Google Drive first
            try:
                # Check if Google Drive is configured
                if not hasattr(self, 'google_drive_config') or not self.google_drive_config or not self.google_drive_config.is_configured():
                    QMessageBox.warning(self, "Google Drive Not Configured", 
                                      "Google Drive is not configured. Please configure it first using the '☁️ Google Drive' button.")
                return

                # Backup original path
                self._original_input_image_path = self.input_image_path
                logging.info(f"Uploading local file to Google Drive: {self.input_image_path}")
                
                # Update status
                self.update_status("🔄 Uploading image to Google Drive...", "⏳")
                
                self._perform_google_drive_upload_for_local_file()
                
                # Verify the upload was successful
                if not self.input_image_path.startswith(('http://', 'https://')):
                    QMessageBox.critical(self, "Upload Failed", "Local file upload to Google Drive failed. Please try again or use the '☁️ Google Drive' button to upload manually.")
                    return
                    
                logging.info(f"Successfully uploaded local file to Google Drive: {self.input_image_path}")
                
                # Update status
                self.update_status("✅ Image uploaded to Google Drive", "✅")
            except Exception as e:
                logging.error(f"Failed to upload local file to Google Drive: {e}")
                self.update_status("❌ Upload failed", "❌")
                QMessageBox.critical(self, "Upload Failed", f"Failed to upload local image to Google Drive: {str(e)}")
                return

        # Determine connection mode
        mode = getattr(self, 'connection_mode', 'Gateway')
        if mode == 'Direct RunPod':
            # Direct RunPod uses VisionForge API key
            endpoint_url = "https://api.runpod.ai/v2/qwen-image-t2i/run"
            api_key = self.gen_api_key_input.text().strip()
        elif mode == 'VisionForge Server':
            # VisionForge Server mode: use the endpoint from the input field
            endpoint_url = self.gen_endpoint_input.text().strip()
            api_key = self.gen_api_key_input.text().strip()
        else:
            # Gateway mode: use working gateway from fallback list via client
            endpoint_url = "http://127.0.0.1:9090"  # Will be resolved by client.find_working_gateway()
            api_key = self.gen_api_key_input.text().strip()
        
        if not api_key:
            QMessageBox.warning(self, "Configuration", "Please enter your Gateway API key in the Generation tab")
            return
        
        # Additional validation for VisionForge Server mode
        if mode == 'RunPod Server' and not endpoint_url:
            QMessageBox.warning(self, "Configuration", "Please enter your VisionForge Server endpoint in the Generation tab")
            return

        # Update status for editing start
        self.update_status("🔄 Starting image editing...", "⏳")
        
        self.generate_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.save_btn.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Initializing...")

        # Get parameters
        negative_prompt = self.negative_prompt_input.toPlainText().strip()
        seed = self.seed_spin.value()
        output_format = self.output_format_combo.currentText()
        # Read from dropdown; map "(keep original)" to default size
        _edit_size_choice = self.size_input.currentText() if hasattr(self.size_input, 'currentText') else ""
        size = "1024*1024" if _edit_size_choice in ("", "(keep original)") else _edit_size_choice
        enable_safety_checker = self.safety_checker_checkbox.isChecked()
        true_cfg_scale = self.cfg_scale_spin.value()
        num_inference_steps = self.inference_steps_spin.value()

        # Create client and start editing
        try:
            # Use the currently active client
            if not self.client:
                # Initialize client if not already done
                if self.client_type == 'direct_runpod':
                    from improved_direct_client import ImprovedDirectRunPodClient
                    self.client = ImprovedDirectRunPodClient(endpoint_url, api_key)
                else:
                    self.client = QwenImageEditClient(endpoint_url, api_key)
            
            self.image_editor = QwenImageEditor(
                self.client, prompt, negative_prompt, self.input_image_path,
                seed, output_format, size, enable_safety_checker,
                true_cfg_scale, num_inference_steps
            )
            self.image_editor.result_ready.connect(self.display_image)
            self.image_editor.progress_updated.connect(self.update_progress)
            self.image_editor.error_occurred.connect(self.handle_error)
            self.image_editor.finished.connect(self.editing_finished)
            self.image_editor.start()
            logging.info("Qwen image editing thread started")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to start image editing: {str(e)}")
            self.editing_finished()

    def update_progress(self, value: int) -> None:
        self.progress_bar.setValue(value)
        if value < 30:
            self.progress_bar.setFormat("Submitting to RunPod...")
        elif value < 80:
            self.progress_bar.setFormat("Processing on RunPod...")
        else:
            self.progress_bar.setFormat("Finalizing...")

    def display_image(self, image: Image.Image, metadata) -> None:
        self.current_image = image
        self.current_metadata = metadata or {}
        
        # Convert PIL image to QPixmap
        img_byte_arr = io.BytesIO()
        image.save(img_byte_arr, format="PNG")
        image_data = img_byte_arr.getvalue()
        
        # Set image data for click-to-view functionality
        self.image_label.set_image_data(image_data)
        
        qimage = QImage.fromData(image_data)
        pixmap = QPixmap.fromImage(qimage)
        
        # Scale to fit the label while maintaining aspect ratio
        scaled_pixmap = pixmap.scaled(
            self.image_label.size(), 
            Qt.KeepAspectRatio, 
            Qt.SmoothTransformation
        )
        self.image_label.setPixmap(scaled_pixmap)
        
        # Clear the placeholder text
        self.image_label.setText("")
        
        self.save_btn.setEnabled(True)
        
        # Credit deduction is handled by the gateway automatically
        # Refresh UI now and again shortly after to reflect server-side balance
        self.update_credit_display()
        QTimer.singleShot(3000, self.force_refresh_credits)  # Force refresh after 3 seconds
        
        logging.info("Qwen edited image ready for display")
        
        # Update status for successful editing
        self.update_status(
            "✅ Image edited successfully! Ready to save.",
            "✏️",
            show_generation_info=True,
            generation_details="💾 Click 'Save Image' to save the edited result"
        )
        
        # Auto-use edited image as input if checkbox is checked
        if self.auto_use_edited_checkbox.isChecked():
            self.auto_set_edited_as_input()


    def resize_image_with_method(self, image, target_width, target_height, method):
        """Resize image using the specified method"""
        from PIL import Image, ImageOps
        import numpy as np
        
        # Convert QPixmap to PIL Image if needed
        if hasattr(image, 'toImage'):
            # QPixmap
            qimg = image.toImage()
            width = qimg.width()
            height = qimg.height()
            ptr = qimg.bits()
            ptr.setsize(qimg.byteCount())
            arr = np.array(ptr).reshape(height, width, 4)
            pil_image = Image.fromarray(arr, 'RGBA')
        else:
            # Already PIL Image
            pil_image = image
        
        if method == "Stretch to fit":
            return pil_image.resize((target_width, target_height), Image.Resampling.LANCZOS)
        
        elif method == "Crop to fit (center)":
            # Calculate scaling factor to fill the target dimensions
            scale = max(target_width / pil_image.width, target_height / pil_image.height)
            new_width = int(pil_image.width * scale)
            new_height = int(pil_image.height * scale)
            
            # Resize maintaining aspect ratio
            resized = pil_image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            
            # Crop to target dimensions from center
            left = (new_width - target_width) // 2
            top = (new_height - target_height) // 2
            right = left + target_width
            bottom = top + target_height
            
            return resized.crop((left, top, right, bottom))
        
        elif method == "Fit with padding (letterbox)":
            # Calculate scaling factor to fit within target dimensions
            scale = min(target_width / pil_image.width, target_height / pil_image.height)
            new_width = int(pil_image.width * scale)
            new_height = int(pil_image.height * scale)
            
            # Resize maintaining aspect ratio
            resized = pil_image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            
            # Create new image with target dimensions and paste resized image in center
            result = Image.new('RGBA', (target_width, target_height), (0, 0, 0, 0))
            left = (target_width - new_width) // 2
            top = (target_height - new_height) // 2
            result.paste(resized, (left, top))
            
            return result
        
        elif method == "Smart crop (AI-powered)":
            # For now, use center crop as a fallback
            # In a real implementation, you might use OpenCV or other libraries for smart cropping
            return self.resize_image_with_method(image, target_width, target_height, "Crop to fit (center)")
        
        else:
            # Default to stretch
            return pil_image.resize((target_width, target_height), Image.Resampling.LANCZOS)

    def save_image(self) -> None:
        if not self.current_image:
            return
        
        # Show save dialog
        dialog = SaveImageDialog(self, is_generation=False)
        if dialog.exec_() != QDialog.Accepted:
            return
        
        try:
            # Get save options from dialog
            options = dialog.get_save_options()
            target_width = options['width']
            target_height = options['height']
            resize_method = options['resize_method']
            
            # Resize image if needed
            if target_width != 1024 or target_height != 1024:
                resized_image = self.resize_image_with_method(
                    self.current_image, target_width, target_height, resize_method
                )
            else:
                resized_image = self.current_image
            
            # Use default save directory with subfolder for edited images
            save_dir = Path(self.default_save_dir) / "runs-qwen-edit"
            img_path, txt_path = self.save_image_to_dir(save_dir, resized_image)
            self.update_status(f"💾 Image saved to: {img_path.name} ({target_width}x{target_height})", "💾")
            QMessageBox.information(self, "Saved", f"Saved to:\n{img_path}\n{txt_path}\nSize: {target_width}x{target_height}")
        except Exception as e:
            self.update_status(f"❌ Save failed: {str(e)}", "⚠️")
            QMessageBox.critical(self, "Error", f"Failed to save image: {str(e)}")

    def save_image_to_dir(self, target_dir: Path, image_to_save=None) -> tuple:
        target_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        uniq = uuid4().hex[:8]
        base_name = f"qwen_edit_{timestamp}_{uniq}"
        img_path = target_dir / f"{base_name}.png"
        txt_path = target_dir / f"{base_name}.txt"

        # Use provided image or current image
        image = image_to_save if image_to_save is not None else self.current_image
        
        # Save the image
        if hasattr(image, 'save'):
            # PIL Image
            image.save(str(img_path))
        else:
            # QPixmap
            image.save(str(img_path))
        
        # Set the saved image path for click-to-view functionality
        self.image_label.set_image_path(str(img_path))
        
        meta_lines = [
            f"time: {timestamp}",
            f"file: {img_path.name}",
        ]
        # Add image save details
        try:
            if hasattr(image, 'size'):
                w, h = image.size
            else:
                # QPixmap
                w = image.width() if hasattr(image, 'width') else None
                h = image.height() if hasattr(image, 'height') else None
            if w and h:
                meta_lines.append(f"size: {w}x{h}")
                # Aspect ratio simplified
                from math import gcd
                g = gcd(int(w), int(h)) if isinstance(w, int) and isinstance(h, int) else 1
                ar_w = int(w // g) if g else w
                ar_h = int(h // g) if g else h
                meta_lines.append(f"aspect_ratio: {ar_w}:{ar_h}")
        except Exception:
            pass
        # Include resize method if known
        resize_method = (self.current_metadata or {}).get('resize_method') if isinstance(self.current_metadata, dict) else None
        if resize_method:
            meta_lines.append(f"resize_method: {resize_method}")
        for k, v in (self.current_metadata or {}).items():
            meta_lines.append(f"{k}: {v}")
        txt_path.write_text("\n".join(meta_lines), encoding="utf-8")
        return img_path, txt_path

    def handle_error(self, error_msg: str) -> None:
        logging.error(f"GUI received error: {error_msg}")
        self.update_status(f"❌ Editing failed: {error_msg}", "⚠️")
        QMessageBox.critical(self, "Error", f"An error occurred: {error_msg}")
        self.editing_finished()

    def editing_finished(self) -> None:
        self.generate_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.progress_bar.setFormat("Editing complete")
        # Refresh credit display after successful editing
        self.update_credit_display()
    
    def show_credit_purchase_dialog(self) -> None:
        """Show the credit purchase dialog when user runs out of credits"""
        dialog = CreditPurchaseDialog(self)
        if dialog.exec() == QDialog.Accepted:
            # The CreditPurchaseDialog handles adding credits to the gateway
            # Just refresh the display to show the new balance
            self.update_credit_display()
            
            # Get the updated balance for the message
            current_balance = self.get_gateway_credit_balance()
            QMessageBox.information(self, "Credits Added", 
                                  f"Credits have been added to your account!\n\nCurrent balance: {current_balance} credits")
    
    def update_credit_display(self) -> None:
        """Update the credit display in the UI"""
        try:
            gateway_credits = self.get_gateway_credit_balance()
            if gateway_credits >= 0:
                # Update the credit balance label
                # Show integer credits only (gateway already has correct amounts)
                try:
                    self.credit_balance_label.setText(f"Credits: {int(float(gateway_credits))}")
                except Exception:
                    self.credit_balance_label.setText(f"Credits: {gateway_credits}")
                
                # Color code based on credit level
                if gateway_credits == 0:
                    self.credit_balance_label.setStyleSheet("""
                        QLabel {
                            background-color: #f8d7da;
                            border: 1px solid #f5c6cb;
                            border-radius: 4px;
                            padding: 4px 8px;
                            font-weight: bold;
                            color: #721c24;
                            min-width: 80px;
                        }
                    """)
                elif gateway_credits < 5:
                    self.credit_balance_label.setStyleSheet("""
                        QLabel {
                            background-color: #fff3cd;
                            border: 1px solid #ffeaa7;
                            border-radius: 4px;
                            padding: 4px 8px;
                            font-weight: bold;
                            color: #856404;
                            min-width: 80px;
                        }
                    """)
                else:
                    self.credit_balance_label.setStyleSheet("""
                        QLabel {
                            background-color: #d4edda;
                            border: 1px solid #c3e6cb;
                            border-radius: 4px;
                            padding: 4px 8px;
                            font-weight: bold;
                            color: #155724;
                            min-width: 80px;
                        }
                    """)
                
                logging.info(f"Updated credit display: {int(float(gateway_credits))} credits")
            else:
                # No API key or error
                self.credit_balance_label.setText("Credits: --")
                self.credit_balance_label.setStyleSheet("""
                    QLabel {
                        background-color: #e9ecef;
                        border: 1px solid #ced4da;
                        border-radius: 4px;
                        padding: 4px 8px;
                        font-weight: bold;
                        color: #6c757d;
                        min-width: 80px;
                    }
                """)
        except Exception as e:
            logging.error(f"Failed to update credit display: {e}")
            self.credit_balance_label.setText("Credits: Error")
            self.credit_balance_label.setStyleSheet("""
                QLabel {
                    background-color: #f8d7da;
                    border: 1px solid #f5c6cb;
                    border-radius: 4px;
                    padding: 4px 8px;
                    font-weight: bold;
                    color: #721c24;
                    min-width: 80px;
                }
            """)
    
    def get_gateway_credit_balance(self) -> float:
        """Get current credit balance from gateway using fallback system"""
        try:
            # Get the API key from the UI
            api_key = self.gen_api_key_input.text().strip()
            logging.info(f"Getting credit balance for API key: {api_key[:8] if api_key else 'None'}...")
            
            if not api_key:
                logging.warning("No API key found in UI")
                return 0
            
            # Check if we're in Gateway mode and have a working client
            if hasattr(self, 'client_type') and self.client_type == 'gateway' and hasattr(self, 'client') and self.client:
                try:
                    credits = self.client.get_credit_balance()
                    logging.info(f"Found API key with {credits} credits via gateway client")
                    return float(credits)
                except Exception as e:
                    logging.warning(f"Gateway client failed, trying direct API: {e}")
            
            # Fallback: Try direct gateway API calls
            try:
                # Try local gateway first
                local_gateway = "http://127.0.0.1:9090"
                response = requests.get(
                    f"{local_gateway}/credits/{api_key}",
                    timeout=5
                )
                if response.status_code == 200:
                    data = response.json()
                    credits = data.get('credits', 0)
                    logging.info(f"Found API key with {credits} credits via local gateway")
                    return float(credits)
            except Exception as e:
                logging.debug(f"Local gateway not available: {e}")
            
            # Try other gateway URLs from fallback list
            try:
                # Load fallback URLs
                fallback_urls = []
                try:
                    with open("fallback_urls.json", "r") as f:
                        fallback_data = json.load(f)
                        fallback_urls = fallback_data.get("urls", [])
                except:
                    pass
                
                # Try each fallback URL
                for url in fallback_urls:
                    try:
                        response = requests.get(
                            f"{url}/credits/{api_key}",
                            timeout=5
                        )
                        if response.status_code == 200:
                            data = response.json()
                            credits = data.get('credits', 0)
                            logging.info(f"Found API key with {credits} credits via gateway {url}")
                            return float(credits)
                    except Exception as e:
                        logging.debug(f"Gateway {url} not available: {e}")
                        continue
            except Exception as e:
                logging.debug(f"Fallback gateway check failed: {e}")
            
            # Never simulate credits. Always return real gateway credits only.
            
            # No gateway found, return 0
            logging.warning("No working gateway found for credit balance")
            return 0.0
            
        except Exception as e:
            logging.error(f"Failed to get credit balance: {e}")
            return 0.0
    
    def load_credit_balance_on_startup(self) -> None:
        """Load and display credit balance when API key is loaded on startup"""
        try:
            gateway_credits = self.get_gateway_credit_balance()
            if gateway_credits >= 0:
                logging.info(f"Loaded API key with {gateway_credits} credits")
                # Update the credit display
                self.update_credit_display()
        except Exception as e:
            logging.error(f"Failed to load credit balance on startup: {e}")
            # Still update display to show error state
            self.update_credit_display()
    
    def on_api_key_changed(self) -> None:
        """Handle API key text change - update credit balance automatically"""
        try:
            api_key = self.gen_api_key_input.text().strip()
            if api_key and len(api_key) > 10:  # Only update if key looks valid
                logging.info(f"API key changed, updating credit balance for: {api_key[:8]}...")
                # Update credit display with new API key
                self.update_credit_display()
        except Exception as e:
            logging.error(f"Failed to update credit balance on API key change: {e}")
    
    def deduct_gateway_credit(self, amount: float = 1.0, operation: str = "Image Processing") -> bool:
        """Deduct credits from the gateway after successful operation"""
        try:
            api_key = self.gen_api_key_input.text().strip()
            if not api_key:
                logging.warning("No API key available for credit deduction")
                return False
            
            # Get current credit balance
            current_credits = self.get_gateway_credit_balance()
            
            if current_credits < amount:
                logging.warning(f"Insufficient credits: {current_credits} < {amount}")
                return False
            
            # For now, we'll just update the UI to reflect the deduction
            # The actual deduction happens on the gateway side during the API call
            logging.info(f"Credits deducted: {amount} for {operation}")
            
            # Update the credit display to show the new balance
            self.update_credit_display()
            return True
            
        except Exception as e:
            logging.error(f"Failed to deduct gateway credit: {e}")
            return False
    
    def show_credit_deduction(self, amount: int = 1) -> None:
        """Show immediate credit deduction to user before gateway processes it"""
        try:
            # Get current credit balance
            current_credits = self.get_gateway_credit_balance()
            if current_credits >= 0:
                # Show immediate deduction (user-friendly)
                new_credits = int(float(current_credits)) - amount
                if new_credits < 0:
                    new_credits = 0
                
                # Update all credit labels immediately with visual feedback
                self.credit_balance_label.setText(f"Credits: {new_credits} (-{amount})")
                if hasattr(self, 'credits_label'):
                    self.credits_label.setText(f"Credits: {new_credits} (-{amount})")
                if hasattr(self, 'gen_credits_label'):
                    self.gen_credits_label.setText(f"Credits: {new_credits} (-{amount})")
                
                # Add visual feedback with color change
                self.credit_balance_label.setStyleSheet("""
                    QLabel {
                        background-color: #fff3cd;
                        border: 2px solid #ffc107;
                        border-radius: 4px;
                        padding: 4px 8px;
                        font-weight: bold;
                        color: #856404;
                        min-width: 80px;
                    }
                """)
                
                # Reset color after 2 seconds
                QTimer.singleShot(2000, self.update_credit_display)
                
                logging.info(f"Showed immediate credit deduction: {amount} credits (new balance: {new_credits})")
        except Exception as e:
            logging.error(f"Failed to show credit deduction: {e}")
    
    def force_refresh_credits(self) -> None:
        """Force a fresh credit balance fetch and UI update"""
        try:
            logging.info("Force refreshing credit balance...")
            # Clear any cached gateway URL to force fresh discovery
            if hasattr(self, 'current_gateway_url'):
                self.current_gateway_url = None
            if hasattr(self, '_working_gateway_url'):
                self._working_gateway_url = None
            
            # Force fresh credit fetch
            self.update_credit_display()
            logging.info("Credit balance refreshed")
        except Exception as e:
            logging.error(f"Failed to force refresh credits: {e}")
    
    def save_api_key(self) -> None:
        """Save the current API key and working gateway endpoint to secure storage"""
        api_key = self.gen_api_key_input.text().strip()
        if api_key:
            # Find working gateway endpoint for this API key
            working_endpoint = self.find_working_gateway_for_key(api_key)
            
            if self.api_key_storage.save_api_key(api_key, working_endpoint):
                logging.info(f"API key and endpoint saved securely: {working_endpoint}")
                # Load credit balance for the new key
                self.load_credit_balance_on_startup()
                
                endpoint_info = f"\n\nWorking Gateway: {working_endpoint}" if working_endpoint else "\n\nNo working gateway found - will use fallback system"
                QMessageBox.information(self, "API Key Saved", 
                                      f"API key saved securely!{endpoint_info}\n\nCredit balance will be updated automatically.")
            else:
                QMessageBox.warning(self, "Save Error", "Failed to save API key securely.")
        else:
            QMessageBox.warning(self, "No API Key", "Please enter an API key before saving.")
    
    def find_working_gateway_for_key(self, api_key: str) -> str:
        """Find working gateway endpoint for the given API key"""
        try:
            # Create a temporary client to find working gateway
            from VisionForge import QwenImageEditClient
            client = QwenImageEditClient("http://127.0.0.1:9090", api_key)
            working_gateway = client.find_working_gateway()
            
            logging.info(f"Found working gateway for API key: {working_gateway}")
            return working_gateway
            
        except Exception as e:
            logging.warning(f"Failed to find working gateway for API key: {e}")
            return ""
    
    def clear_saved_api_key(self) -> None:
        """Clear the saved API key"""
        if self.api_key_storage.clear_api_key():
            self.gen_api_key_input.clear()
            # Update credit display to show no key state
            self.update_credit_display()
            QMessageBox.information(self, "API Key Cleared", "Saved API key has been cleared.")
        else:
            QMessageBox.warning(self, "Clear Error", "Failed to clear saved API key.")
    
    def show_credit_balance(self) -> None:
        """Show the current credit balance to the user"""
        gateway_credits = self.get_gateway_credit_balance()
        try:
            credits_int = int(float(gateway_credits))
        except Exception:
            credits_int = gateway_credits
        QMessageBox.information(self, "Credit Balance", 
                              f"Current credit balance: {credits_int} credits\n\n"
                              f"Credits are used for:\n"
                              f"• Image generation (1 credit per image)\n"
                              f"• Image editing (1 credit per edit)\n\n"
                              f"To purchase more credits, use the 'Buy Credits' option in the Credits menu.")

    def cancel_editing(self) -> None:
        if self.image_editor and self.image_editor.isRunning():
            logging.info("Cancelling image editing by user request...")
            self.image_editor.stop()
            self.image_editor.wait()
            self.generate_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            self.progress_bar.setFormat("Cancelled")

    def closeEvent(self, event) -> None:  # type: ignore[override]
        if self.image_editor and self.image_editor.isRunning():
            self.image_editor.stop()
            self.image_editor.wait()
        event.accept()

    def auto_verify_connection_on_startup(self) -> None:
        """Automatically verify connection on startup if we have saved credentials"""
        try:
            endpoint_url = self.gen_endpoint_input.text().strip()
            api_key = self.gen_api_key_input.text().strip()
            
            if not endpoint_url or not api_key:
                return
                
            # Test connection in background
            client = QwenImageEditClient(endpoint_url, api_key)
            result = client.test_connection()
            
            if result.get("status") == "success":
                self.visionforge_connection_verified = True
                self.update_status("✅ Auto-connected to VisionForge - Ready for image generation", "✅")
                logging.info("Auto-verified VisionForge connection on startup")
            else:
                logging.warning(f"Auto-connection failed: {result.get('message', 'Unknown error')}")
        except Exception as e:
            logging.warning(f"Auto-connection verification failed: {e}")

    def open_github_repo(self, event):
        """Open the VisionForge GitHub repository in the default browser"""
        try:
            import webbrowser
            webbrowser.open("https://github.com/Dahandla/VisionForge")
        except Exception as e:
            logging.error(f"Failed to open GitHub repo: {e}")
            QMessageBox.warning(self, "Error", "Could not open GitHub repository")

    def create_image_generation_tab(self):
        """Create the Image Generation tab with text-to-image functionality"""
        # Create the main widget for this tab
        gen_tab_widget = QWidget()
        gen_layout = QHBoxLayout(gen_tab_widget)
        gen_layout.setSpacing(25)
        gen_layout.setContentsMargins(0, 0, 0, 0)
        
        # Left side - Generation Controls
        left_controls_container = QWidget()
        left_controls_container.setMaximumWidth(450)
        left_controls_layout = QVBoxLayout(left_controls_container)
        left_controls_layout.setSpacing(3)  # Reduced from 5 to 3 for more compact layout
        # left_controls_layout.addItem(QSpacerItem(0, 0, QSizePolicy.Minimum, QSizePolicy.Expanding))
        # Right side - Settings & Advanced Controls  
        right_controls_container = QWidget()
        right_controls_container.setMaximumWidth(350)
        right_controls_container.setStyleSheet("""
            QWidget {
                background-color: transparent;
                padding: 10px;
            }
        """)
        right_controls_layout = QVBoxLayout(right_controls_container)
        right_controls_layout.setSpacing(10)
        right_controls_layout.setContentsMargins(15, 15, 15, 15)
        
        # Right side header
        right_header = QLabel("⚙️ Settings & Controls")
        right_header.setStyleSheet("""
            font-size: 16px; 
            font-weight: bold; 
            color: #ffffff; 
            padding: 10px; 
            background-color: #000000; 
            border-radius: 8px; 
            margin-bottom: 10px;
        """)
        right_header.setAlignment(Qt.AlignCenter)
        right_header.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        right_header.setFixedHeight(44)
        right_controls_layout.addWidget(right_header)

        # Center - Generated image display
        center_container = QWidget()
        center_container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        center_layout = QVBoxLayout(center_container)
        center_layout.setContentsMargins(0, 0, 0, 0)
        
        # Generated image header - smaller and more compact
        gen_image_header = QLabel("🎨 Generated Image")
        gen_image_header.setStyleSheet("""
            font-size: 14px; 
            font-weight: bold; 
            color: #ffffff; 
            padding: 3px 6px; 
            background-color: #2d2d2d; 
            border-radius: 4px; 
            margin-bottom: 2px;
        """)
        gen_image_header.setAlignment(Qt.AlignCenter)
        gen_image_header.setMaximumHeight(25)
        center_layout.addWidget(gen_image_header)
        
        # Generated image display - larger and more space
        self.gen_image_label = ClickableImageLabel()
        self.gen_image_label.setAlignment(Qt.AlignCenter)
        # Image label has its own click-to-view functionality
        self.gen_image_label.setStyleSheet("""
            QLabel {
                background-color: #2d2d2d;
                border: 2px solid #404040;
                border-radius: 8px;
                color: #808080;
            }
        """)
        self.gen_image_label.setMinimumSize(500, 500)
        self.gen_image_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.gen_image_label.setMaximumHeight(600)
        self.gen_image_label.setText("Generated images will appear here")
        center_layout.addWidget(self.gen_image_label)
        
        # Add image controls below the image
        gen_image_controls = QHBoxLayout()
        self.gen_save_btn = QPushButton("💾 Save Generated Image")
        self.gen_save_btn.clicked.connect(self.save_generated_image)
        self.gen_save_btn.setEnabled(False)
        self.gen_save_btn.setToolTip("Save the generated image to your computer with custom aspect ratio and size options.")
        self.gen_save_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                min-width: 120px;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:disabled {
                background-color: #6c757d;
                color: #ffffff;
            }
        """)
        gen_image_controls.addWidget(self.gen_save_btn)
        gen_image_controls.addStretch()
        center_layout.addLayout(gen_image_controls)

        # LEFT SIDE: Generation Controls
        
        # Logo above generation controls
        self.gen_logo_label = QLabel()
        self.gen_logo_label.setAlignment(Qt.AlignCenter)
        self.gen_logo_label.setStyleSheet("background: transparent; margin-bottom: 6px;")
        # Make logo clickable to open GitHub repo
        self.gen_logo_label.mousePressEvent = self.open_github_repo
        left_controls_layout.addWidget(self.gen_logo_label)
        # Set initial logo based on theme
        self.update_generation_logo()

        # VisionForge Configuration Section (Collapsible) - MOVED DIRECTLY UNDER LOGO
        self.gen_runpod_collapsible = CollapsibleBox("🔗 VisionForge Configuration")
        
        gen_runpod_layout = QVBoxLayout()
        
        # Endpoint URL
        endpoint_label = QLabel("🔗")
        endpoint_label.setToolTip("Generation Endpoint: The VisionForge API endpoint for image generation. This endpoint creates new images from text prompts.")
        gen_runpod_layout.addWidget(endpoint_label)
        self.gen_endpoint_input = QLineEdit("http://xlqksjfue89axx-9090.proxy.runpod.net")
        self.gen_endpoint_input.setPlaceholderText("Enter your full VisionForge endpoint URL")
        self.gen_endpoint_input.setToolTip("Enter the complete VisionForge endpoint URL for image generation. This endpoint is used for generating new images from text prompts.")
        gen_runpod_layout.addWidget(self.gen_endpoint_input)
        
        # Image Edit Endpoint
        edit_endpoint_label = QLabel("✏️")
        edit_endpoint_label.setToolTip("Image Edit Endpoint: The VisionForge API endpoint for image editing. This should end with /runsync for synchronous processing.")
        gen_runpod_layout.addWidget(edit_endpoint_label)
        
        self.edit_endpoint_input = QLineEdit("http://xlqksjfue89axx-9090.proxy.runpod.net")
        self.edit_endpoint_input.setPlaceholderText("Enter your full VisionForge-Edit endpoint URL (including /runsync)")
        self.edit_endpoint_input.setToolTip("Enter the complete VisionForge endpoint URL for image editing. This endpoint is used for editing existing images with text prompts.")
        gen_runpod_layout.addWidget(self.edit_endpoint_input)
        
        # API Key with Credit Balance
        api_key_container = QHBoxLayout()
        
        api_key_label = QLabel("🔑")
        api_key_label.setToolTip("VisionForge API Key: Your client API key for VisionForge. This replaces direct API access.")
        api_key_container.addWidget(api_key_label)
        
        # Credit balance display
        self.credit_balance_label = QLabel("Credits: --")
        self.credit_balance_label.setStyleSheet("""
            QLabel {
                background-color: #e9ecef;
                border: 1px solid #ced4da;
                border-radius: 4px;
                padding: 4px 8px;
                font-weight: bold;
                color: #495057;
                min-width: 80px;
            }
        """)
        self.credit_balance_label.setToolTip("Current credit balance for this API key")
        api_key_container.addWidget(self.credit_balance_label)
        
        # Refresh credits button
        self.refresh_credits_btn = QPushButton("🔄")
        self.refresh_credits_btn.setToolTip("Refresh credit balance")
        self.refresh_credits_btn.clicked.connect(self.update_credit_display)
        self.refresh_credits_btn.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 12px;
                min-width: 24px;
                max-width: 24px;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)
        api_key_container.addWidget(self.refresh_credits_btn)
        
        api_key_container.addStretch()
        gen_runpod_layout.addLayout(api_key_container)
        self.gen_api_key_input = QLineEdit()
        self.gen_api_key_input.setEchoMode(QLineEdit.Password)
        self.gen_api_key_input.setPlaceholderText("Enter your VisionForge API key")
        # Connect text change event to update credit balance
        self.gen_api_key_input.textChanged.connect(self.on_api_key_changed)
        # Load API key from secure storage
        saved_api_key = self.api_key_storage.load_api_key()
        if saved_api_key:
            self.gen_api_key_input.setText(saved_api_key)
            # Auto-load credit balance when API key is loaded
            self.load_credit_balance_on_startup()
            
            # Load saved endpoint if available
            saved_data = self.api_key_storage.load_api_data()
            if saved_data and 'working_endpoint' in saved_data:
                self.gen_endpoint_input.setText(saved_data['working_endpoint'])
                # Mark as setup completed if we have both key and endpoint
                self.initial_setup_completed = True
                # Try to verify connection automatically
                self.auto_verify_connection_on_startup()
        gen_runpod_layout.addWidget(self.gen_api_key_input)
        
        # API Key management buttons
        api_key_buttons_layout = QHBoxLayout()
        
        self.save_api_key_btn = QPushButton("💾 Save Key")
        self.save_api_key_btn.setToolTip("Save API key securely for future use")
        self.save_api_key_btn.clicked.connect(self.save_api_key)
        self.save_api_key_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                padding: 5px 10px;
                border: none;
                border-radius: 3px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        
        self.clear_api_key_btn = QPushButton("🗑️ Clear")
        self.clear_api_key_btn.setToolTip("Clear saved API key")
        self.clear_api_key_btn.clicked.connect(self.clear_saved_api_key)
        self.clear_api_key_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                padding: 5px 10px;
                border: none;
                border-radius: 3px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
        """)
        
        api_key_buttons_layout.addWidget(self.save_api_key_btn)
        api_key_buttons_layout.addWidget(self.clear_api_key_btn)
        api_key_buttons_layout.addStretch()
        
        gen_runpod_layout.addLayout(api_key_buttons_layout)
        
        # Test Connection Button
        self.gen_test_connection_btn = QPushButton("🔍 Test Connection")
        self.gen_test_connection_btn.clicked.connect(self.test_gen_runpod_connection)
        self.gen_test_connection_btn.setToolTip("Test the connection to your VisionForge endpoints. This will verify your API key and endpoints are working correctly for both image editing and generation.")
        self.gen_test_connection_btn.setStyleSheet("""
            QPushButton {
                background-color: #17a2b8;
                min-width: 120px;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #138496;
            }
        """)
        gen_runpod_layout.addWidget(self.gen_test_connection_btn)
        
        self.gen_runpod_collapsible.setContentLayout(gen_runpod_layout)
        left_controls_layout.addWidget(self.gen_runpod_collapsible)

        # Left side header - UPDATED LAYOUT with QFrame for better control
        left_header_frame = QFrame()
        left_header_frame.setStyleSheet("""
            QFrame {
                background-color: #000000;
                border-radius: 6px;
                margin: 2px;
            }
        """)
        left_header_frame.setFixedHeight(35)  # Fixed height for tighter control
        
        left_header_layout = QHBoxLayout(left_header_frame)
        left_header_layout.setContentsMargins(8, 4, 8, 4)  # Tight margins: left, top, right, bottom
        left_header_layout.setSpacing(0)
        
        left_header = QLabel("🧠 Image Generation Controls")
        left_header.setStyleSheet("""
            font-size: 14px; 
            font-weight: bold; 
            color: #ffffff;
            background-color: transparent;
            border: none;
            padding: 0px;
            margin: 0px;
        """)
        left_header.setAlignment(Qt.AlignCenter)
        left_header_layout.addWidget(left_header)
        
        left_controls_layout.addWidget(left_header_frame)
        
        # Add extra spacing between header and Generation Parameters
        spacing_widget = QWidget()
        spacing_widget.setFixedHeight(15)  # Add 15px of spacing
        left_controls_layout.addWidget(spacing_widget)

        # Generation Parameters Section - MOVED TO TOP, REDUCED SPACING
        gen_params_group = QGroupBox("🎨 Generation Parameters")
        gen_params_group.setMaximumHeight(250)  # Increased height for better usability
        gen_params_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 2px solid #17a2b8;
                border-radius: 5px;
                margin-top: 5px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
        """)
        gen_params_layout = QVBoxLayout(gen_params_group)
        gen_params_layout.setSpacing(2)  # Further reduced spacing between elements
        
        # Prompt section
        gen_prompt_label = QLabel("✏️")
        gen_prompt_label.setStyleSheet("font-weight: bold; font-size: 16px;")
        gen_prompt_label.setToolTip("Generation Prompt: Describe the image you want to generate")
        gen_prompt_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        gen_prompt_label.setFixedHeight(20)
        gen_params_layout.addWidget(gen_prompt_label)
        
#         gen_prompt_info = QLabel("""💡 Describe the image you want to generate - Best Practices:
# Typography clarity: If the image must contain text, specify the exact wording, placement, and style (e.g., "upper-right billboard reads 'SALE 50%' in bold condensed sans").
# Layout & composition: Call out subject placement (center/left/hero crop), camera cues (50 mm, shallow DOF), and lighting (soft golden hour rim light).
# Style control: Add descriptors like photorealistic, editorial fashion, Portra-style color, cinematic lighting, minimalist poster.
# Iteration strategy: Start at 1024×1024 for speed; increase size for final output. Fix seed to reproduce winning looks.
# Production hardening: Add retries, capped polling/backoff, and consider webhooks for async pipelines. Cache by (prompt, size, seed).""")
        # gen_prompt_info.setStyleSheet("color: #17a2b8; font-size: 12px; padding: 3px; background-color: #1a1a1a; border-radius: 3px;")
        # gen_prompt_info.setWordWrap(True)
        # gen_params_layout.addWidget(gen_prompt_info)
        
        self.gen_prompt_input = QTextEdit()
        self.gen_prompt_input.setToolTip("""💡 Generation Prompt Tips (Font Size 14):

• Be specific about text: "billboard reads 'SALE 50%' in bold sans-serif"
• Describe composition: "subject centered, shallow depth of field, golden hour lighting"
• Add style keywords: "photorealistic, cinematic lighting, minimalist poster"
• Start with 1024×1024 for speed, increase for final output
• Use fixed seeds to reproduce successful results""")
        self.gen_prompt_input.setPlaceholderText("e.g., 'a beautiful sunset over mountains' or 'a futuristic city skyline'")
        self.gen_prompt_input.setMaximumHeight(60)  # Further reduced from 70 to 60
        self.gen_prompt_input.setMinimumHeight(50)  # Set minimum height for consistency
        self.gen_prompt_input.setLineWrapMode(QTextEdit.WidgetWidth)
        self.gen_prompt_input.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.gen_prompt_input.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        # Remove hardcoded dark styling - let it use the theme system
        # self.gen_prompt_input.setStyleSheet("""
        #     QTextEdit {
        #         background-color: #1a1a1a;
        #         border: 1px solid #404040;
        #         border-radius: 3px;
        #         padding: 5px;
        #         font-size: 12px;
        #     }
        # """)
        self.gen_prompt_input.setToolTip("Describe the image you want to generate")
        gen_params_layout.addWidget(self.gen_prompt_input)
        
        # Audio recording widget for generation prompt input
        self.gen_prompt_audio_recorder = AudioRecorderWidget(self.gen_prompt_input)
        gen_params_layout.addWidget(self.gen_prompt_audio_recorder)
        
        # Negative Prompt section - REDUCED SPACING
        gen_negative_label = QLabel("🚫")
        gen_negative_label.setStyleSheet("font-weight: bold; margin-top: 3px; font-size: 16px;")  # Reduced from 10px to 3px
        gen_negative_label.setToolTip("Negative Prompt: Describe elements you want to avoid in the generated image")
        gen_negative_label.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        gen_negative_label.setFixedHeight(20)
        gen_params_layout.addWidget(gen_negative_label)
        
        self.gen_negative_prompt_input = QTextEdit()
        self.gen_negative_prompt_input.setPlaceholderText("Describe what you DON'T want in the generated image")
        self.gen_negative_prompt_input.setMaximumHeight(40)  # Further reduced from 50 to 40
        self.gen_negative_prompt_input.setMinimumHeight(35)  # Set minimum height for consistency
        self.gen_negative_prompt_input.setLineWrapMode(QTextEdit.WidgetWidth)
        self.gen_negative_prompt_input.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.gen_negative_prompt_input.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        # Remove hardcoded dark styling - let it use the theme system
        # self.gen_negative_prompt_input.setStyleSheet("""
        #     QTextEdit {
        #         background-color: #1a1a1a;
        #         border: 1px solid #404040;
        #         border-radius: 3px;
        #         padding: 5px;
        #         font-size: 12px;
        #     }
        # """)
        self.gen_negative_prompt_input.setToolTip("Describe what you DON'T want in the image")
        gen_params_layout.addWidget(self.gen_negative_prompt_input)
        
        left_controls_layout.addWidget(gen_params_group)

        # Image Settings Section
        gen_image_settings_group = QGroupBox("📐 Image Settings")
        gen_image_settings_layout = QVBoxLayout(gen_image_settings_group)
        
        # Image Size - Fixed to 1024x1024
        gen_size_label = QLabel("📏 Image Size: 1024×1024")
        # Remove hardcoded dark background - let it use the theme system
        gen_size_label.setStyleSheet("font-weight: bold; padding: 8px; border-radius: 4px; font-size: 14px;")
        gen_size_label.setToolTip("Image Size: Fixed at 1024×1024 for optimal performance and compatibility")
        gen_image_settings_layout.addWidget(gen_size_label)
        
        # Size info
        gen_size_info = QLabel("💡 All images are generated at 1024×1024 for consistent quality and performance")
        # Remove hardcoded dark background - let it use the theme system
        gen_size_info.setStyleSheet("color: #17a2b8; font-size: 12px; padding: 3px; border-radius: 3px;")
        gen_size_info.setWordWrap(True)
        gen_image_settings_layout.addWidget(gen_size_info)
        
        # CFG Scale
        gen_cfg_scale_label = QLabel("🎯 How close to follow prompt")
        gen_cfg_scale_label.setStyleSheet("font-weight: bold;  margin-top: 10px; font-size: 12px;")#color: #ffffff;
        gen_cfg_scale_label.setToolTip("CFG Scale: Controls how closely the model follows the prompt")
        gen_image_settings_layout.addWidget(gen_cfg_scale_label)
        
        self.gen_cfg_scale_spin = QDoubleSpinBox()
        self.gen_cfg_scale_spin.setRange(1.0, 20.0)
        self.gen_cfg_scale_spin.setValue(4.0)
        self.gen_cfg_scale_spin.setSingleStep(0.5)
        self.gen_cfg_scale_spin.setDecimals(1)
        self.gen_cfg_scale_spin.setToolTip("CFG Scale controls prompt adherence. 4.0 is recommended. Higher = more prompt following, lower = more creative freedom.")
        gen_image_settings_layout.addWidget(self.gen_cfg_scale_spin)
        
        # Inference Steps
        gen_steps_label = QLabel("⚙️ How long to process")
        gen_steps_label.setStyleSheet("font-weight: bold; margin-top: 10px; font-size: 14px;")#color: #ffffff;
        gen_steps_label.setToolTip("Inference Steps: Number of denoising steps for generation")
        gen_image_settings_layout.addWidget(gen_steps_label)
        
        self.gen_inference_steps_spin = QSpinBox()
        self.gen_inference_steps_spin.setRange(10, 100)
        self.gen_inference_steps_spin.setValue(50)
        self.gen_inference_steps_spin.setToolTip("Number of denoising steps. 50 is recommended for good quality. More steps = better quality but slower processing.")
        gen_image_settings_layout.addWidget(self.gen_inference_steps_spin)
        
        right_controls_layout.addWidget(gen_image_settings_group)

        # Advanced Parameters Section (Collapsible)
        gen_advanced_collapsible = CollapsibleBox("⚙️ Advanced Parameters", hide_widget=gen_image_settings_group)
        gen_advanced_layout = QVBoxLayout()
        gen_advanced_collapsible.setContentLayout(gen_advanced_layout)
        
        # Variation (Seed)
        gen_seed_label = QLabel("🎲 Variation:")
        gen_seed_label.setStyleSheet("font-weight: bold; font-size: 12px;")
        gen_advanced_layout.addWidget(gen_seed_label)
        self.gen_seed_spin = QSpinBox()
        self.gen_seed_spin.setRange(-1, 2147483647)
        self.gen_seed_spin.setValue(-1)
        self.gen_seed_spin.setToolTip("-1 for random variation, or set a specific value for reproducible results")
        gen_advanced_layout.addWidget(self.gen_seed_spin)
        
        # Safety Checker
        self.gen_safety_checker_checkbox = QCheckBox("Enable Safety Checker")
        self.gen_safety_checker_checkbox.setChecked(True)
        self.gen_safety_checker_checkbox.setToolTip("Enable content safety checks (recommended)")
        gen_advanced_layout.addWidget(self.gen_safety_checker_checkbox)
        
        
        right_controls_layout.addWidget(gen_advanced_collapsible)

        # Add spacing before progress and buttons section
        # --- Credit System ---
        self.gen_credits_label = QLabel("Credits: --")
        self.gen_credits_label.setStyleSheet("font-weight: bold; color: #28a745; font-size: 12px;")
        self.gen_credits_label.setMinimumWidth(120)  # Ensure enough space for credit display

        self.gen_buy_btn = QPushButton("💳 Buy Credits")
        self.gen_buy_btn.clicked.connect(self.show_credit_purchase_dialog)
        self.gen_buy_btn.setToolTip("Open the credit purchase dialog to buy more credits for image generation. Credits are used for both image editing and generation.")
        self.gen_buy_btn.setStyleSheet("""
            QPushButton {
                background-color: #ffc107;
                color: #000000;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #e0a800;
            }
        """)

        self.gen_verify_payment_btn = QPushButton("✅ Verify Payment")
        self.gen_verify_payment_btn.clicked.connect(self.verify_payment_completion)
        self.gen_verify_payment_btn.setToolTip("Verify that your payment has been processed and add the purchased credits to your account.")
        self.gen_verify_payment_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: #ffffff;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        self.gen_verify_payment_btn.setVisible(False)  # Hidden by default


        credits_layout = QHBoxLayout()
        credits_layout.addWidget(self.gen_credits_label)
        credits_layout.addStretch(1)  # Reduced stretch
        credits_layout.addWidget(self.gen_verify_payment_btn)
        credits_layout.addWidget(self.gen_buy_btn)
        credits_layout.setSpacing(10)  # Add some spacing between elements

        right_controls_layout.addLayout(credits_layout)

        right_controls_layout.addSpacing(20)

        # Progress and Buttons Section
        gen_progress_buttons_group = QGroupBox("🎯 Generation Controls")
        gen_progress_buttons_layout = QVBoxLayout(gen_progress_buttons_group)
        
        # Progress bar
        self.gen_progress_bar = QProgressBar()
        self.gen_progress_bar.setRange(0, 100)
        self.gen_progress_bar.setTextVisible(True)
        self.gen_progress_bar.setFormat("Idle")
        self.gen_progress_bar.setVisible(False)
        self.gen_progress_bar.setStyleSheet("""
            QProgressBar {
                border: 2px solid #404040;
                border-radius: 6px;
                text-align: center;
                background-color: #3c3c3c;
                color: #ffffff;
                font-weight: bold;
                min-height: 25px;
            }
            QProgressBar::chunk {
                background-color: #0078d4;
            }
        """)
        gen_progress_buttons_layout.addWidget(self.gen_progress_bar)
        
        # Generate button
        self.gen_generate_btn = QPushButton("🚀 Generate Image")
        self.gen_generate_btn.clicked.connect(self.run_image_generation)
        self.gen_generate_btn.setToolTip("Generate a new image from your text prompt using the VisionForge AI model. Make sure you have entered a prompt and configured your settings first.")
        self.gen_generate_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                min-height: 45px;
                font-size: 12px;
                color: #ffffff;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
            QPushButton:disabled {
                background-color: #6c757d;
                color: #ffffff;
            }
        """)
        gen_progress_buttons_layout.addWidget(self.gen_generate_btn)
        
        # Stop button
        self.gen_stop_btn = QPushButton("⏹️ Stop Generation")
        self.gen_stop_btn.clicked.connect(self.stop_gen_generation)
        self.gen_stop_btn.setEnabled(False)
        self.gen_stop_btn.setToolTip("Stop the current image generation process. This will cancel the AI processing and reset the interface to allow starting a new generation.")
        self.gen_stop_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                min-height: 45px;
                color: #ffffff;
                font-weight: bold;
                border-radius: 8px;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
            QPushButton:disabled {
                background-color: #6c757d;
                color: #ffffff;
            }
        """)
        gen_progress_buttons_layout.addWidget(self.gen_stop_btn)
        
        right_controls_layout.addWidget(gen_progress_buttons_group)

        # Add all sections to the main layout
        gen_layout.addWidget(left_controls_container)
        gen_layout.addWidget(center_container)
        gen_layout.addWidget(right_controls_container)
        
        # In create_image_generation_tab() method, change this line:
        self.tab_widget.addTab(gen_tab_widget, "🎨 Image Generate")  # This becomes FIRST
        # And in __init__, change this:
        self.tab_widget.addTab(self.edit_tab, "🖊️ Image Edit")       # This becomes SECOND
                
        # Store references to widgets for later use
        self.gen_tab_widget = gen_tab_widget
        self.gen_image_settings_group = gen_image_settings_group
        self.gen_advanced_collapsible = gen_advanced_collapsible
        
        # Update the generate_tab reference to point to the actual widget
        self.generate_tab = gen_tab_widget

    def save_generated_image(self) -> None:
        """Save the generated image"""
        if not hasattr(self, 'current_gen_image') or not self.current_gen_image:
            return
        
        # Show save dialog
        dialog = SaveImageDialog(self, is_generation=True)
        if dialog.exec_() != QDialog.Accepted:
            return
        
        try:
            # Get save options from dialog
            options = dialog.get_save_options()
            target_width = options['width']
            target_height = options['height']
            resize_method = options['resize_method']
            
            # Convert bytes to PIL Image for processing
            from PIL import Image
            import io
            pil_image = Image.open(io.BytesIO(self.current_gen_image))
            
            # Resize image if needed
            if target_width != 1024 or target_height != 1024:
                resized_image = self.resize_image_with_method(
                    pil_image, target_width, target_height, resize_method
                )
            else:
                resized_image = pil_image
            
            # Use default save directory with subfolder for generated images
            save_dir = Path(self.default_save_dir) / "runs-qwen-generate"
            img_path, txt_path = self.save_generated_image_to_dir(save_dir, resized_image)
            self.update_status(f"💾 Generated image saved to: {img_path.name} ({target_width}x{target_height})", "💾")
            QMessageBox.information(self, "Saved", f"Generated image saved to:\n{img_path}\n{txt_path}\nSize: {target_width}x{target_height}")
        except Exception as e:
            self.update_status(f"❌ Save failed: {str(e)}", "⚠️")
            QMessageBox.critical(self, "Error", f"Failed to save generated image: {str(e)}")

    def save_generated_image_to_dir(self, target_dir: Path, image_to_save=None) -> tuple:
        """Save generated image to specified directory"""
        target_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        uniq = uuid4().hex[:8]
        base_name = f"qwen_generate_{timestamp}_{uniq}"
        img_path = target_dir / f"{base_name}.png"
        txt_path = target_dir / f"{base_name}.txt"

        # Save the image data
        if image_to_save is not None:
            # Use provided PIL Image
            image_to_save.save(str(img_path))
        else:
            # Use original bytes data
            with open(img_path, 'wb') as f:
                f.write(self.current_gen_image)
        
        # Set the saved image path for click-to-view functionality
        self.gen_image_label.set_image_path(str(img_path))
        
        # Save metadata
        meta_lines = [
            f"time: {timestamp}",
            f"file: {img_path.name}",
        ]
        # Add generated image details
        try:
            if image_to_save is not None:
                w, h = image_to_save.size
            else:
                from PIL import Image as PILImage
                with PILImage.open(str(img_path)) as iminfo:
                    w, h = iminfo.size
            meta_lines.append(f"size: {w}x{h}")
            from math import gcd
            g = gcd(int(w), int(h)) if isinstance(w, int) and isinstance(h, int) else 1
            ar_w = int(w // g) if g else w
            ar_h = int(h // g) if g else h
            meta_lines.append(f"aspect_ratio: {ar_w}:{ar_h}")
        except Exception:
            pass
        resize_method = (self.current_gen_metadata or {}).get('resize_method') if isinstance(self.current_gen_metadata, dict) else None
        if resize_method:
            meta_lines.append(f"resize_method: {resize_method}")
        for k, v in (self.current_gen_metadata or {}).items():
            meta_lines.append(f"{k}: {v}")
        txt_path.write_text("\n".join(meta_lines), encoding="utf-8")
        return img_path, txt_path

    def test_gen_runpod_connection(self) -> None:
        """Test the connection to gateway for image generation (forced)"""
        # Use VisionForge Server mode for testing
        endpoint_url = self.gen_endpoint_input.text().strip()
        api_key = self.gen_api_key_input.text().strip()
        
        if not api_key:
            QMessageBox.warning(self, "Configuration", "Please enter your VisionForge API key in the Generation tab")
            return
            
        if not endpoint_url:
            QMessageBox.warning(self, "Configuration", "Please enter your VisionForge Server endpoint in the Generation tab")
            return
        
        try:
            client = QwenImageEditClient(endpoint_url, api_key)
            result = client.test_connection()
            
            if result.get("status") == "success":
                message = result.get('message', 'Successfully connected!')
                gateway_url = result.get('gateway_url', 'Unknown')
                
                # Mark connection as verified and setup as completed
                self.visionforge_connection_verified = True
                self.initial_setup_completed = True
                
                # Save the API key and endpoint
                self.api_key_storage.save_api_key(api_key, endpoint_url)
                
                # Show different message if using fallback
                if "fallback" in message.lower():
                    QMessageBox.information(self, "Connection Test", 
                        f"✅ {message}\n\nUsing fallback gateway: {gateway_url}\n\nSetup completed! You can now generate images.")
                else:
                    QMessageBox.information(self, "Connection Test", 
                        f"✅ {message}\n\nSetup completed! You can now generate images.")
                
                # Update status
                self.update_status("✅ VisionForge connection verified - Ready for image generation", "✅")
            else:
                QMessageBox.warning(self, "Connection Test", 
                    f"⚠️ {result.get('message', 'Unexpected response format')}")
        except Exception as e:
            QMessageBox.critical(self, "Connection Test", f"❌ Failed to connect: {str(e)}")

    def gen_generation_finished(self) -> None:
        """Handle completion of image generation"""
        # Update UI state
        self.gen_generate_btn.setEnabled(True)
        self.gen_stop_btn.setEnabled(False)
        self.gen_progress_bar.setVisible(False)
        
        # Re-enable image selection buttons if they were disabled
        self.select_image_btn.setEnabled(True)
        self.clear_image_btn.setEnabled(True)
        self.sample_image_btn.setEnabled(True)
        self.upload_hosting_btn.setEnabled(True)
        
        logging.info("Image generation completed")

    def run_image_generation(self) -> None:
        """Run image generation using the Qwen-Image T2I model"""
        prompt = self.gen_prompt_input.toPlainText().strip()
        if not prompt:
            QMessageBox.warning(self, "Warning", "Please enter a generation prompt")
            return

        # Check if initial setup is completed
        if not self.initial_setup_completed:
            self.show_startup_setup_dialog()
            return

        # Check if VisionForge connection is verified
        if not self.visionforge_connection_verified:
            self.show_connection_required_dialog()
            return

        # Check if user has enough credits before starting (but don't deduct yet)
        # Get current credit balance from gateway
        gateway_credits = self.get_gateway_credit_balance()
        if gateway_credits < 1:
            self.show_credit_purchase_dialog()
            return

        # Determine connection mode
        mode = getattr(self, 'connection_mode', 'Gateway')
        if mode == 'Direct RunPod':
            endpoint_url = "https://api.runpod.ai/v2/qwen-image-t2i/run"
            api_key = self.gen_api_key_input.text().strip()
        elif mode == 'VisionForge Server':
            # VisionForge Server mode: use the endpoint from the input field
            endpoint_url = self.gen_endpoint_input.text().strip()
            api_key = self.gen_api_key_input.text().strip()
        else:
            endpoint_url = "http://127.0.0.1:9090"
            api_key = self.gen_api_key_input.text().strip()
        
        if not api_key:
            QMessageBox.warning(self, "Configuration", "Please enter your Gateway API key in the Generation tab")
            return
        
        # Additional validation for VisionForge Server mode
        if mode == 'RunPod Server' and not endpoint_url:
            QMessageBox.warning(self, "Configuration", "Please enter your VisionForge Server endpoint in the Generation tab")
            return

        # Update status for generation start
        self.update_status("🔄 Starting image generation...", "⏳")
        
        self.gen_generate_btn.setEnabled(False)
        self.gen_stop_btn.setEnabled(True)
        self.gen_save_btn.setEnabled(False)
        self.gen_progress_bar.setVisible(True)
        self.gen_progress_bar.setValue(0)
        self.gen_progress_bar.setFormat("Initializing...")

        # Get parameters
        negative_prompt = self.gen_negative_prompt_input.toPlainText().strip()
        seed = self.gen_seed_spin.value()
        enable_safety_checker = self.gen_safety_checker_checkbox.isChecked()
        true_cfg_scale = self.gen_cfg_scale_spin.value()
        num_inference_steps = self.gen_inference_steps_spin.value()
        
        # Fixed size - always 1024x1024
        size = "1024*1024"

        # Create client and start generation
        try:
            # Use the currently active client
            if not self.client:
                # Initialize client if not already done
                if self.client_type == 'direct_runpod':
                    from improved_direct_client import ImprovedDirectRunPodClient
                    self.client = ImprovedDirectRunPodClient(endpoint_url, api_key)
                else:
                    self.client = QwenImageEditClient(endpoint_url, api_key)
            
            self.image_generator = QwenImageGenerator(
                self.client, prompt, negative_prompt, size, seed, enable_safety_checker,
                true_cfg_scale, num_inference_steps
            )
            self.image_generator.result_ready.connect(self.display_generated_image)
            self.image_generator.progress_updated.connect(self.update_gen_progress)
            self.image_generator.error_occurred.connect(self.handle_error)
            self.image_generator.finished.connect(self.gen_generation_finished)
            self.image_generator.start()
            logging.info("Qwen image generation thread started")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to start image generation: {str(e)}")
            self.gen_generation_finished()

    def update_gen_progress(self, value: int) -> None:
        """Update the progress bar for image generation"""
        self.gen_progress_bar.setValue(value)
        if value < 30:
            self.gen_progress_bar.setFormat("Submitting to RunPod...")
        elif value < 80:
            self.gen_progress_bar.setFormat("Processing on RunPod...")
        else:
            self.gen_progress_bar.setFormat("Finalizing...")

    def display_generated_image(self, image_data: bytes, metadata: dict) -> None:
        """Display the generated image"""
        self.current_gen_image = image_data
        self.current_gen_metadata = metadata or {}
        
        # Store the generated image data for cross-tab usage
        self.generated_image_data = image_data
        self.generated_image_metadata = metadata or {}
        
        # Set image data for click-to-view functionality
        self.gen_image_label.set_image_data(image_data)
        
        # Convert bytes to QPixmap
        pixmap = QPixmap()
        pixmap.loadFromData(image_data)
        
        if not pixmap.isNull():
            # Scale the image to fit the label while maintaining aspect ratio
            scaled_pixmap = pixmap.scaled(
                self.gen_image_label.size(), 
                Qt.KeepAspectRatio, 
                Qt.SmoothTransformation
            )
            self.gen_image_label.setPixmap(scaled_pixmap)
            
            # Clear the placeholder text
            self.gen_image_label.setText("")
            
            self.gen_save_btn.setEnabled(True)
            
            # Credit deduction is handled by the gateway automatically
            # Refresh UI now and again shortly after to reflect server-side balance
            self.update_credit_display()
            QTimer.singleShot(3000, self.force_refresh_credits)  # Force refresh after 3 seconds
            
            logging.info("VisionForge generated image ready for display")
            
            # Re-enable image selection buttons if they were disabled
            # But only if the "Use Generated Image" checkbox is not checked
            if not self.use_generated_image_checkbox.isChecked():
                self.select_image_btn.setEnabled(True)
                self.clear_image_btn.setEnabled(True)
                self.sample_image_btn.setEnabled(True)
                self.upload_hosting_btn.setEnabled(True)
            
            # Update status instead of showing pop-up
            self.update_status(
                "✅ Image generated successfully! Ready for editing.",
                "🎨",
                show_generation_info=True,
                generation_details="🔄 Use in Image Edit tab by checking 'Use Generated Image' checkbox"
            )
        else:
            self.gen_image_label.setText("Failed to load generated image")
            logging.error("Failed to create QPixmap from generated image data")

    def auto_set_edited_as_input(self) -> None:
        """Automatically set the edited image as input for the next edit"""
        if self.current_image is not None:
            # Save the edited image temporarily and upload to Google Drive
            try:
                import tempfile
                with tempfile.NamedTemporaryFile(suffix='.png', delete=False) as temp_file:
                    # Convert PIL image to bytes
                    img_byte_arr = io.BytesIO()
                    self.current_image.save(img_byte_arr, format="PNG")
                    temp_file.write(img_byte_arr.getvalue())
                    temp_path = temp_file.name
                
                # Upload to Google Drive automatically (like generated images)
                self.input_image_path = temp_path
                self._perform_google_drive_upload_for_edited_image()
                
                # Clean up temp file
                os.unlink(temp_path)
                
                # Update the input image display
                self.update_input_image_display()
                
                # Uncheck the "Use Generated Image" checkbox since we're using edited image
                # Block signals to prevent triggering toggle_generated_image_usage
                self.use_generated_image_checkbox.blockSignals(True)
                self.use_generated_image_checkbox.setChecked(False)
                self.use_generated_image_checkbox.blockSignals(False)
                
                # Re-enable other image selection methods (user can change input if needed)
                self.select_image_btn.setEnabled(True)
                self.clear_image_btn.setEnabled(True)
                self.sample_image_btn.setEnabled(True)
                self.upload_hosting_btn.setEnabled(True)
                
                logging.info(f"Edited image automatically uploaded to Google Drive and set as input for next edit. Input path: {self.input_image_path}")
                
                # Notify via status instead of popup
                self.update_status("✅ Image edited successfully — auto-applied as next input.", "🔄")
                    
            except Exception as e:
                logging.error(f"Failed to auto-set edited image as input: {e}")
                QMessageBox.warning(self, "Auto-Workflow Error", f"Failed to set edited image as input: {str(e)}")
        else:
            logging.warning("No edited image available for auto-application")

    def auto_set_generated_as_input(self) -> None:
        """Automatically set the generated image as input for the editing tab"""
        if self.generated_image_data is not None:
            # Set the generated image as input
            self.input_image_path = "generated_image"
            self.input_image_path_label.setText("Generated Image (Auto-Applied)")
            self.input_image_path_label.setStyleSheet("color: #17a2b8; font-weight: bold;")
            self.input_image_path_label.setToolTip("Using the automatically applied generated image")
            
            # Update the input image display
            self.update_input_image_display()
            
            # Automatically check the "Use Generated Image" checkbox in the edit tab
            self.use_generated_image_checkbox.setChecked(True)
            
            # Disable other image selection methods temporarily
            self.select_image_btn.setEnabled(False)
            self.clear_image_btn.setEnabled(False)
            self.sample_image_btn.setEnabled(False)
            self.upload_hosting_btn.setEnabled(False)
            
            logging.info("Generated image automatically set as input for editing")
        else:
            logging.warning("No generated image data available for auto-application")

    def load_save_directory_preference(self):
        """Load the default save directory preference from settings"""
        try:
            settings_file = Path("visionforge_settings.json")
            if settings_file.exists():
                with open(settings_file, 'r') as f:
                    settings = json.load(f)
                    return settings.get('default_save_dir', str(Path.cwd()))
            return str(Path.cwd())
        except Exception:
            return str(Path.cwd())
    
    def save_directory_preference(self, directory):
        """Save the default save directory preference"""
        try:
            settings_file = Path("visionforge_settings.json")
            settings = {}
            if settings_file.exists():
                with open(settings_file, 'r') as f:
                    settings = json.load(f)
            
            settings['default_save_dir'] = str(directory)
            with open(settings_file, 'w') as f:
                json.dump(settings, f, indent=2)
        except Exception as e:
            print(f"Failed to save directory preference: {e}")
    
    def choose_save_directory(self):
        """Let user choose a default save directory"""
        current_dir = self.default_save_dir
        directory = QFileDialog.getExistingDirectory(
            self, 
            "Choose Default Save Directory", 
            current_dir,
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks
        )
        if directory:
            self.default_save_dir = directory
            self.save_directory_preference(directory)
            self.update_status(f"📂 Save directory set to: {directory}", "📂")
            QMessageBox.information(self, "Directory Set", f"Default save directory set to:\n{directory}")

    def show_fallback_urls_dialog(self):
        """Show the fallback URLs management dialog"""
        dialog = FallbackUrlsDialog(self)
        
        # Get current fallback URLs from a client instance
        try:
            api_key = self.gen_api_key_input.text().strip()
            if api_key:
                client = QwenImageEditClient("http://127.0.0.1:9090", api_key)
                dialog.set_urls(client.fallback_urls)
            else:
                # Use default URLs if no API key
                dialog.set_urls([
                    "http://127.0.0.1:9090",
                    "https://api.runpod.ai/v2/qwen-image-edit/run",
                    "https://api.runpod.ai/v2/qwen-image-t2i/run"
                ])
        except Exception as e:
            logging.error(f"Error loading fallback URLs: {e}")
            dialog.set_urls([
                "http://127.0.0.1:9090",
                "https://api.runpod.ai/v2/qwen-image-edit/run",
                "https://api.runpod.ai/v2/qwen-image-t2i/run"
            ])
        
        if dialog.exec_() == QDialog.Accepted:
            # Reload fallback URLs dynamically
            if hasattr(self, 'client') and self.client:
                self.client.reload_fallback_urls()
            QMessageBox.information(self, "Success", "Fallback URLs updated and reloaded!")

    def create_status_section(self):
        """Create the status section at the bottom of the window"""
        self.status_widget = QWidget()
        self.status_widget.setMaximumHeight(80)
        self.status_widget.setStyleSheet("""
            QWidget {
                background-color: #2b2b2b;
                border-top: 2px solid #404040;
                padding: 8px;
            }
        """)
        
        status_layout = QHBoxLayout(self.status_widget)
        status_layout.setContentsMargins(10, 5, 10, 5)
        
        # Status icon
        self.status_icon = QLabel("ℹ️")
        self.status_icon.setStyleSheet("font-size: 12px; color: #17a2b8;")
        status_layout.addWidget(self.status_icon)
        
        # Status message
        self.status_message = QLabel("Ready - Select an image to edit or enter a prompt to generate")
        self.status_message.setStyleSheet("""
            QLabel {
                color: #ffffff;
                font-size: 12px;
                padding: 5px;
            }
        """)
        self.status_message.setWordWrap(True)
        status_layout.addWidget(self.status_message, 1)
        
        # Generation info (hidden by default)
        self.generation_info = QLabel("")
        self.generation_info.setStyleSheet("""
            QLabel {
                color: #28a745;
                font-size: 12px;
                padding: 5px;
                background-color: #1a1a1a;
                border-radius: 3px;
            }
        """)
        self.generation_info.setWordWrap(True)
        self.generation_info.hide()
        status_layout.addWidget(self.generation_info)

        # Connection mode toggle (Gateway vs Direct RunPod)
        try:
            # Use PySide2 widgets (same as the rest of the app)
            from PySide2.QtWidgets import QComboBox, QPushButton
            self.connection_mode = getattr(self, 'connection_mode', 'Gateway')
            
            # Add a label for the connection mode
            connection_label = QLabel("Connection Mode:")
            connection_label.setStyleSheet("font-size: 12px; font-weight: bold;")
            status_layout.addWidget(connection_label)
            
            self.connection_mode_combo = QComboBox()
            self.connection_mode_combo.addItems(["Gateway", "Direct API", "VisionForge Server"])
            # Set current selection based on existing state
            if self.connection_mode == "Gateway":
                idx = 0
            elif self.connection_mode == "Direct API":
                idx = 1
            elif self.connection_mode == "VisionForge Server":
                idx = 2
            else:
                idx = 2  # Default to VisionForge Server
            self.connection_mode_combo.setCurrentIndex(idx)
            self.connection_mode_combo.setToolTip("Select how to connect for edit/generate requests")
            self.connection_mode_combo.setStyleSheet("""
                QComboBox {
                    background-color: #404040;
                    color: #ffffff;
                    border: 1px solid #606060;
                    border-radius: 4px;
                    padding: 4px 8px;
                    min-width: 120px;
                }
                QComboBox::drop-down {
                    border: none;
                }
                QComboBox::down-arrow {
                    image: none;
                    border-left: 5px solid transparent;
                    border-right: 5px solid transparent;
                    border-top: 5px solid #ffffff;
                }
            """)
            
            self.connection_apply_btn = QPushButton("Apply")
            self.connection_apply_btn.setToolTip("Apply connection mode")
            self.connection_apply_btn.clicked.connect(self.apply_connection_mode)
            self.connection_apply_btn.setStyleSheet("""
                QPushButton {
                    background-color: #007bff;
                    color: #ffffff;
                    border: none;
                    border-radius: 4px;
                    padding: 4px 12px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #0056b3;
                }
            """)
            
            status_layout.addWidget(self.connection_mode_combo)
            status_layout.addWidget(self.connection_apply_btn)
            
            # Add some spacing
            status_layout.addSpacing(10)
            
        except Exception as e:
            # If UI components fail to load, keep going without the toggle
            print(f"Failed to create connection mode UI: {e}")
            pass

    def update_status(self, message, icon="ℹ️", show_generation_info=False, generation_details=""):
        """Update the status message and icon"""
        self.status_message.setText(message)
        self.status_icon.setText(icon)
        
        if show_generation_info and generation_details:
            self.generation_info.setText(generation_details)
            self.generation_info.show()
        else:
            self.generation_info.hide()

    def apply_connection_mode(self):
        """Apply the selected connection mode for operations (Gateway or Direct RunPod)."""
        try:
            mode_text = self.connection_mode_combo.currentText() if hasattr(self, 'connection_mode_combo') else 'VisionForge Server'
            self.connection_mode = mode_text
            
            # Initialize client type
            if not hasattr(self, 'client_type'):
                self.client_type = 'gateway'
            
            if mode_text == "Gateway":
                self.client_type = "gateway"
                self.update_status("🌐 Connected in Gateway Mode", "✅")
                # Re-initialize client to use QwenImageEditClient (gateway client)
                api_key = self.gen_api_key_input.text().strip()
                if api_key:
                    # Gateway mode uses fallback discovery, start with default endpoint
                    self.client = QwenImageEditClient("http://127.0.0.1:9090", api_key)
                    logging.info(f"Initialized Gateway client for fallback discovery")
                else:
                    logging.warning("No API key provided for Gateway mode")
            elif mode_text == "Direct RunPod":
                # Disable direct mode in client distributions
                self.client_type = "gateway"
                self.update_status("🔐 Direct RunPod Mode disabled. Using Gateway.", "✅")
                api_key = self.gen_api_key_input.text().strip()
                if api_key:
                    self.client = QwenImageEditClient("http://127.0.0.1:9090", api_key)
                else:
                    logging.warning("No API key provided for Gateway mode")
            elif mode_text == "VisionForge Server":
                self.client_type = "visionforge_server"
                self.update_status("🖥️ Connected in VisionForge Server Mode", "✅")
                # Re-initialize client to use VisionForge Server endpoint
                try:
                    endpoint = self.gen_endpoint_input.text().strip()
                    api_key = self.gen_api_key_input.text().strip()
                    if endpoint and api_key:
                        # Use the existing QwenImageEditClient with the VisionForge Server endpoint
                        # Correct parameter order: QwenImageEditClient(endpoint, api_key)
                        self.client = QwenImageEditClient(endpoint, api_key)
                        logging.info(f"Initialized VisionForge Server client with endpoint: {endpoint}")
                    else:
                        logging.warning("No endpoint or API key provided for VisionForge Server mode")
                except Exception as e:
                    self.update_status(f"❌ Error initializing VisionForge Server client: {str(e)}", "❌")
                    return
            
            # Refresh credits after mode change
            self.update_credit_display()
            # Suppress noisy message; enforce silently
        except Exception as e:
            self.connection_mode = 'Gateway'
            self.update_status(f"❌ Error setting connection mode: {str(e)}", "❌")
            logging.error(f"Connection mode error: {e}")

    def update_credit_display(self):
        """Update both credit labels consistently"""
        # Use the gateway credit system instead of old user credits
        gateway_credits = self.get_gateway_credit_balance()
        
        # Update both credit labels
        # Show integer credits only (gateway already has correct amounts)
        try:
            credits_int = int(float(gateway_credits))
        except Exception:
            credits_int = gateway_credits
        self.credits_label.setText(f"Credits: {credits_int}")
        if hasattr(self, 'gen_credits_label'):
            self.gen_credits_label.setText(f"Credits: {credits_int}")

    def buy_credits(self):
        """
        Credit purchase system - SIMPLIFIED MODE
        
        SIMPLIFIED MODE (Active):
        - Direct credit addition via gateway admin API
        - Bypasses Stripe for testing/development
        - Uses simple input dialog for credit amount
        """
        # Get current API key
        api_key = self.gen_api_key_input.text().strip()
        if not api_key:
            QMessageBox.warning(self, "No API Key", "Please enter an API key first.")
            return
        
        # Get credit amount
        credits, ok = QInputDialog.getInt(self, "Add Credits", "Enter credits to add:", 10, 1, 1000)
        if not ok:
            return
        
        # Add credits via gateway
        try:
            gateway_url = self.gen_gateway_input.text().strip()
            if not gateway_url:
                QMessageBox.warning(self, "No Gateway URL", "Please enter a gateway URL first.")
                return
            
            # Use admin API to add credits
            import requests
            response = requests.post(
                f"{gateway_url}/admin/credits",
                headers={"x-admin-token": "change-me-admin-token"},
                json={"api_key": api_key, "credits": credits},
                timeout=10
            )
            
            if response.status_code == 200:
                result = response.json()
                QMessageBox.information(self, "Success", f"Added {credits} credits!\nNew balance: {result['credits']}")
                self.update_credit_display()
            else:
                QMessageBox.critical(self, "Error", f"Failed to add credits: {response.text}")
                
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to add credits: {str(e)}")

    def process_payment(self, package):
        """Process payment for credit package using Stripe Checkout"""
        metadata = {
            "credits": str(package["credits"]),
            "package_name": package["name"],
            "user_id": "local_user"  # Will be replaced with real user ID later
        }
        
        # URLs for checkout session - prefer stripe_config overrides if present
        try:
            from stripe_config import get_stripe_config
            cfg = get_stripe_config()
            success_url = cfg.get("success_url", "https://example.com/success")
            cancel_url = cfg.get("cancel_url", "https://example.com/cancel")
        except Exception:
            success_url = "https://example.com/success"
            cancel_url = "https://example.com/cancel"
        
        # Show processing dialog
        self.processing_dialog = PaymentProcessingDialog(package, self)
        self.processing_dialog.show()
        
        # Status updates removed to prevent dialog errors
        
        # Create checkout session
        logging.info(f"Creating Stripe checkout session for package: {package['name']}")
        result = self.payment_handler.create_checkout_session(
            price_id=package["stripe_price_id"],
            success_url=success_url,
            cancel_url=cancel_url,
            metadata=metadata
        )
        
        logging.info(f"Checkout session result: {result}")
        
        if result["success"]:
            # Close processing dialog
            if hasattr(self, 'processing_dialog') and self.processing_dialog:
                self.processing_dialog.close()
                self.processing_dialog = None
            
            # Open checkout session in browser
            logging.info(f"Opening browser with URL: {result['url']}")
            import webbrowser
            try:
                webbrowser.open(result["url"])
                logging.info("Browser opened successfully")
            except Exception as e:
                logging.error(f"Failed to open browser: {e}")
                QMessageBox.warning(self, "Browser Error", f"Failed to open browser automatically.\n\nPlease manually open this URL:\n{result['url']}")
            
            # Show message to user about completing payment
            QMessageBox.information(self, "Payment Redirect", 
                                  f"🔗 Redirecting to payment page...\n\n"
                                  f"Please complete your payment in the browser window that opened.\n"
                                  f"Credits will be added automatically once payment is confirmed.\n\n"
                                  f"Package: {package['name']}\n"
                                  f"Credits: {package['credits']}\n"
                                  f"Price: ${package['price']:.2f}")
            
            # Store session info for manual verification
            self.pending_payment = {
                "session_id": result.get("session_id"),
                "package": package,
                "timestamp": time.time()
            }
            
            # Show verify payment buttons
            if hasattr(self, 'verify_payment_btn'):
                self.verify_payment_btn.setVisible(True)
            if hasattr(self, 'gen_verify_payment_btn'):
                self.gen_verify_payment_btn.setVisible(True)
            
            # Set up automatic cleanup timer (30 minutes)
            self.payment_timeout_timer = QTimer()
            self.payment_timeout_timer.timeout.connect(self._handle_payment_timeout)
            self.payment_timeout_timer.setSingleShot(True)
            self.payment_timeout_timer.start(30 * 60 * 1000)  # 30 minutes in milliseconds
            
            # Show option to verify payment manually
            self.show_payment_verification_dialog()
            
            # Note: In a real implementation, you would:
            # 1. Set up a webhook endpoint to receive payment confirmations from Stripe
            # 2. Only add credits when the webhook confirms successful payment
            # 3. Handle payment failures and cancellations appropriately
        else:
            # Close processing dialog
            if hasattr(self, 'processing_dialog') and self.processing_dialog:
                self.processing_dialog.close()
                self.processing_dialog = None
            
            logging.error(f"Stripe checkout session creation failed: {result}")
            QMessageBox.critical(self, "Payment Error", 
                               f"Failed to create payment session: {result.get('error', 'Unknown error')}\n\n"
                               f"Please try again or contact support if the issue persists.")
    
    def show_payment_verification_dialog(self):
        """Show dialog to verify payment completion with better error handling"""
        try:
            if not hasattr(self, 'pending_payment') or not self.pending_payment:
                QMessageBox.warning(self, "No Pending Payment", 
                                  "No payment session found.\n"
                                  "Please start a new payment process.")
                return
                
            package = self.pending_payment.get("package")
            if not package:
                QMessageBox.critical(self, "Payment Data Error", 
                                   "Payment information is missing.\n"
                                   "Please restart the application and try again.")
                self._cleanup_payment_verification()
                return
            
            # Create verification dialog with better messaging
            msg = QMessageBox(self)
            msg.setWindowTitle("Payment Verification Required")
            msg.setIcon(QMessageBox.Information)
            msg.setText("Complete Your Payment")
            msg.setInformativeText(
                f"🌐 A browser window should have opened to complete your payment.\n\n"
                f"📦 Package: {package['name']}\n"
                f"💰 Credits: {package['credits']}\n"
                f"💵 Price: ${package['price']:.2f}\n\n"
                f"📋 Next Steps:\n"
                f"1. Complete payment in the browser window\n"
                f"2. Return to this application\n"
                f"3. Click 'Verify Payment' below\n\n"
                f"⚠️ If the browser didn't open, click 'Open Payment Page' to try again."
            )
            
            verify_btn = msg.addButton("✅ Verify Payment", QMessageBox.AcceptRole)
            open_btn = msg.addButton("🌐 Open Payment Page", QMessageBox.ActionRole)
            cancel_btn = msg.addButton("❌ Cancel Payment", QMessageBox.RejectRole)
            
            # Set default button
            msg.setDefaultButton(verify_btn)
            
            result = msg.exec_()
            clicked_button = msg.clickedButton()
            
            if clicked_button == verify_btn:
                self.verify_payment_completion()
            elif clicked_button == open_btn:
                self._retry_payment_redirect()
            else:
                # User cancelled
                self._handle_payment_cancellation()
                
        except Exception as e:
            QMessageBox.critical(self, "Dialog Error", 
                               f"Error showing payment verification dialog:\n\n{str(e)}")
            self._cleanup_payment_verification()
    
    def _retry_payment_redirect(self):
        """Retry opening the payment page"""
        try:
            if not hasattr(self, 'pending_payment') or not self.pending_payment:
                QMessageBox.warning(self, "No Pending Payment", "No payment to redirect to.")
                return
            
            # Try to get the checkout URL from the payment result
            # This would normally come from the Stripe session
            QMessageBox.information(self, "Payment Page", 
                                  "🔄 Please check your browser for the payment page.\n\n"
                                  "If you don't see it, you may need to:\n"
                                  "1. Check your browser's popup blocker settings\n"
                                  "2. Look for a new browser tab or window\n"
                                  "3. Try clicking 'Buy Credits' again")
            
        except Exception as e:
            QMessageBox.critical(self, "Redirect Error", 
                               f"Error retrying payment redirect:\n\n{str(e)}")
    
    def _handle_payment_cancellation(self):
        """Handle payment cancellation"""
        try:
            # Clear pending payment
            self._cleanup_payment_verification()
            
            # Show informative message
            QMessageBox.information(self, "Payment Cancelled", 
                                  "❌ Payment process cancelled.\n\n"
                                  "No credits were added.\n"
                                  "You can try again anytime by clicking 'Buy Credits'.")
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error handling payment cancellation: {str(e)}")
            self._cleanup_payment_verification()
    
    def verify_payment_completion(self):
        """Verify if Stripe Checkout completed successfully by retrieving the session."""
        try:
            if not hasattr(self, 'pending_payment') or not self.pending_payment:
                QMessageBox.warning(self, "No Pending Payment", "No pending payment to verify.")
                self._cleanup_payment_verification()
                return

            session_id = self.pending_payment.get("session_id")
            package = self.pending_payment.get("package")
            if not session_id or not package:
                QMessageBox.critical(self, "Payment Data Error", "Missing session or package info.")
                self._cleanup_payment_verification()
                return

            # Retrieve session from Stripe
            if not STRIPE_AVAILABLE:
                QMessageBox.critical(self, "Stripe Not Available", "Stripe SDK not installed.")
                return
            from stripe_config import get_stripe_config
            try:
                config = get_stripe_config()
                stripe.api_key = config["secret_key"]
            except Exception:
                # fallback to env
                api_key = os.getenv("STRIPE_SECRET_KEY")
                if not api_key:
                    QMessageBox.critical(self, "Stripe Config Missing", "Set STRIPE_SECRET_KEY or stripe_config.")
                    return
                stripe.api_key = api_key

            session = stripe.checkout.Session.retrieve(session_id, expand=["payment_intent"])
            status = session.get("payment_status") or session.get("status")
            if status == "paid" or (session.get("payment_intent") and session["payment_intent"].get("status") == "succeeded"):
                self._complete_payment_verification(package, session_id)
            else:
                QMessageBox.information(self, "Payment Pending", f"Current status: {status}. Please wait or try Verify again.")
        except Exception as e:
            logging.error(f"Stripe verification error: {e}")
            QMessageBox.critical(self, "Verification Error", f"Error verifying payment: {str(e)}")
            self._cleanup_payment_verification()
    
    def _show_payment_confirmation_dialog(self, package, session_id):
        """Show the payment confirmation dialog with better error handling"""
        # This method is now simplified and handled in verify_payment_completion
        pass
    
    def _complete_payment_verification(self, package, session_id):
        """Complete the payment verification process"""
        try:
            # Add credits
            self.complete_payment(package, {"session_id": session_id})
            
            # Clean up
            self._cleanup_payment_verification()
            
            # Show success message
            QMessageBox.information(self, "Payment Successful! 🎉", 
                                  f"✅ Payment completed successfully!\n\n"
                                  f"📦 Package: {package['name']}\n"
                                  f"💰 Credits Added: {package['credits']}\n"
                                  f"💵 Amount Paid: ${package['price']:.2f}\n\n"
                                  f"Your credits have been added to your account.")
            
        except Exception as e:
            QMessageBox.critical(self, "Payment Completion Error", 
                               f"Error completing payment:\n\n{str(e)}\n\n"
                               "Your payment may have been processed, but credits weren't added.\n"
                               "Please contact support if this issue persists.")
            self._cleanup_payment_verification()
    
    def _handle_payment_not_completed(self):
        """Handle case where user didn't complete payment"""
        try:
            # Clear pending payment
            self._cleanup_payment_verification()
            
            # Show informative message
            QMessageBox.information(self, "Payment Not Completed", 
                                  "❌ No credits were added.\n\n"
                                  "You can try again anytime by clicking 'Buy Credits'.\n"
                                  "Your payment session has been cleared.")
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error handling payment cancellation: {str(e)}")
            self._cleanup_payment_verification()
    
    def _handle_payment_retry(self):
        """Handle case where user wants to retry payment"""
        try:
            if not hasattr(self, 'pending_payment') or not self.pending_payment:
                QMessageBox.warning(self, "No Pending Payment", "No payment to retry.")
                return
            
            package = self.pending_payment.get("package")
            if not package:
                QMessageBox.warning(self, "Invalid Payment Data", "Cannot retry payment - data is invalid.")
                return
            
            # Clear current pending payment
            self._cleanup_payment_verification()
            
            # Restart payment process
            QMessageBox.information(self, "Restarting Payment", 
                                  "🔄 Restarting payment process...\n\n"
                                  "Please complete your payment this time.")
            
            # Call the payment process again
            self.process_payment(package)
            
        except Exception as e:
            QMessageBox.critical(self, "Retry Error", 
                               f"Error restarting payment:\n\n{str(e)}")
            self._cleanup_payment_verification()
    
    def _handle_dialog_closed_unexpectedly(self):
        """Handle case where dialog was closed unexpectedly"""
        try:
            QMessageBox.warning(self, "Payment Verification Cancelled", 
                              "⚠️ Payment verification was cancelled.\n\n"
                              "No credits were added.\n"
                              "You can try again anytime.")
            self._cleanup_payment_verification()
            
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Error handling dialog closure: {str(e)}")
            self._cleanup_payment_verification()
    
    def _cleanup_payment_verification(self):
        """Clean up payment verification state"""
        try:
            # Clear pending payment
            self.pending_payment = None
            
            # Hide verify payment buttons
            if hasattr(self, 'verify_payment_btn'):
                self.verify_payment_btn.setVisible(False)
            if hasattr(self, 'gen_verify_payment_btn'):
                self.gen_verify_payment_btn.setVisible(False)
            
            # Stop and clear timeout timer
            if hasattr(self, 'payment_timeout_timer') and self.payment_timeout_timer:
                self.payment_timeout_timer.stop()
                self.payment_timeout_timer = None
                
        except Exception as e:
            print(f"Warning: Error during payment verification cleanup: {e}")
            # Force cleanup even if there are errors
            self.pending_payment = None
            if hasattr(self, 'payment_timeout_timer'):
                self.payment_timeout_timer = None

    def _handle_payment_timeout(self):
        """Handle payment session timeout"""
        try:
            if hasattr(self, 'pending_payment') and self.pending_payment:
                QMessageBox.warning(self, "Payment Session Expired", 
                                  "⏰ Your payment session has expired (30 minutes).\n\n"
                                  "The 'Verify Payment' button has been hidden.\n"
                                  "Please start a new payment process if you still want to buy credits.")
                
                # Clean up the expired session
                self._cleanup_payment_verification()
            
            # Stop the timer
            if hasattr(self, 'payment_timeout_timer'):
                self.payment_timeout_timer.stop()
                self.payment_timeout_timer = None
                
        except Exception as e:
            print(f"Error handling payment timeout: {e}")
            self._cleanup_payment_verification()
    
    def handle_payment_timeout(self):
        """Handle payment processing timeout (legacy method)"""
        if hasattr(self, 'processing_dialog') and self.processing_dialog:
            self.processing_dialog.close()
            QMessageBox.warning(self, "Payment Timeout", 
                               "Payment processing is taking longer than expected. Please try again.")

    def complete_payment(self, package, payment_result):
        """Complete the payment process"""
        # Close the processing dialog first
        if hasattr(self, 'processing_dialog') and self.processing_dialog:
            self.processing_dialog.close()
            self.processing_dialog = None
        
        # Add credits to gateway instead of local user account
        if self.add_credits_to_gateway(package["credits"]):
            # Update credit display
            self.update_credit_display()
            
            # Log the purchase
            logging.info(f"User purchased {package['credits']} credits for ${package['price']:.2f}")
            
            # Show success message
            QMessageBox.information(self, "Purchase Complete", 
                                  f"🎉 {package['credits']} credits added to your account!\n"
                                  f"Total cost: ${package['price']:.2f}\n"
                                  f"Payment ID: {payment_result.get('payment_intent_id', 'N/A')}")
        else:
            # Show error message if credit addition failed
            QMessageBox.critical(self, "Payment Error", 
                               f"Payment was successful but failed to add credits to your account.\n"
                               f"Please contact support with Payment ID: {payment_result.get('payment_intent_id', 'N/A')}")
    
    def add_credits_to_gateway(self, credits: int) -> bool:
        """Add credits to the gateway for the current API key"""
        try:
            # Get the current API key from secure storage
            api_key = self.api_key_storage.load_api_key()
            if not api_key:
                logging.error("No API key found for credit addition")
                return False
            
            # Use the fallback system to find a working gateway
            from VisionForge import QwenImageEditClient
            client = QwenImageEditClient("http://127.0.0.1:9090", api_key)
            working_gateway = client.find_working_gateway()
            
            logging.info(f"Adding {credits} credits via gateway: {working_gateway}")
            
            # Get current credit balance first
            import requests
            balance_response = requests.get(
                f"{working_gateway}/admin/keys",
                headers={"X-Admin-Token": "change-me-admin-token"},
                timeout=10
            )
            
            if balance_response.status_code != 200:
                logging.error(f"Failed to get current balance: {balance_response.status_code}")
                return False
            
            # Find current balance for this API key
            keys_data = balance_response.json()
            current_balance = 0
            for key_info in keys_data.get("keys", []):
                if key_info.get("key") == api_key:
                    current_balance = key_info.get("credits", 0)
                    break
            
            # Calculate new balance
            new_balance = current_balance + credits
            
            # Set credits to new balance using working gateway
            response = requests.post(
                f"{working_gateway}/admin/keys/{api_key}/credits",
                headers={"X-Admin-Token": "change-me-admin-token"},
                json={"credits": new_balance}
            )
            
            if response.status_code == 200:
                logging.info(f"Successfully added {credits} credits to API key")
                return True
            else:
                logging.error(f"Failed to add credits: {response.status_code} - {response.text}")
                return False
                
        except Exception as e:
            logging.error(f"Error adding credits to gateway: {e}")
            return False

    def stop_gen_generation(self) -> None:
        """Stop the current image generation process"""
        try:
            # Stop the image generator thread
            if hasattr(self, 'image_generator') and self.image_generator:
                self.image_generator._is_running = False
                self.image_generator.quit()
                
                # Wait for thread to finish with timeout
                if not self.image_generator.wait(3000):  # 3 second timeout
                    # Force terminate if it doesn't stop gracefully
                    self.image_generator.terminate()
                    self.image_generator.wait(1000)  # Wait 1 more second
                
                self.image_generator = None
            
            # Reset UI state
            self.gen_generate_btn.setEnabled(True)
            self.gen_stop_btn.setEnabled(False)
            self.gen_progress_bar.setVisible(False)
            self.gen_progress_bar.setValue(0)
            self.gen_progress_bar.setFormat("Stopped")
            
            # Update status for stopped generation
            self.update_status("⏹️ Image generation stopped", "⏹️")
            
            # Show completion message
            QMessageBox.information(self, "Generation Stopped", "Image generation has been stopped successfully.")
            
        except Exception as e:
            # Reset UI state even if there was an error
            self.gen_generate_btn.setEnabled(True)
            self.gen_stop_btn.setEnabled(False)
            self.gen_progress_bar.setVisible(False)
            self.gen_progress_bar.setValue(0)
            self.gen_progress_bar.setFormat("Stopped")
            
            QMessageBox.warning(self, "Stop Error", f"Generation stopped with warning: {str(e)}")


class PaymentProcessingDialog(QDialog):
    """Dialog shown during payment processing"""
    
    def __init__(self, package, parent=None):
        super().__init__(parent)
        self.package = package
        self.setWindowTitle("💳 Processing Payment...")
        self.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))
        self.setModal(True)
        self.setFixedSize(450, 350)
        
        # Apply modern styling
        self.setStyleSheet("""
            QDialog {
                background-color: #f8f9fa;
                color: #333333;
            }
            QLabel {
                color: #333333;
                background-color: transparent;
            }
            QProgressBar {
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                background-color: #ffffff;
                text-align: center;
                font-weight: bold;
            }
            QProgressBar::chunk {
                background-color: #007bff;
                border-radius: 6px;
            }
        """)
        
        layout = QVBoxLayout()
        layout.setSpacing(25)
        layout.setContentsMargins(40, 40, 40, 40)
        
        # Processing icon and message
        message_layout = QVBoxLayout()
        message_layout.setSpacing(10)
        
        # Processing message with icon
        message = QLabel("💳 Processing Your Payment")
        message.setAlignment(Qt.AlignCenter)
        message.setStyleSheet("""
            font-size: 20px; 
            font-weight: bold; 
            color: #007bff;
            margin: 15px;
            padding: 10px;
        """)
        message_layout.addWidget(message)
        
        # Subtitle
        subtitle = QLabel("Please wait while we process your credit purchase...")
        subtitle.setAlignment(Qt.AlignCenter)
        subtitle.setStyleSheet("""
            font-size: 12px; 
            color: #666666;
            margin: 10px;
            padding: 5px;
        """)
        message_layout.addWidget(subtitle)
        
        layout.addLayout(message_layout)
        
        # Package info in a styled box
        package_box = QWidget()
        package_box.setStyleSheet("""
            QWidget {
                background-color: #ffffff;
                border: 2px solid #e0e0e0;
                border-radius: 10px;
                padding: 15px;
            }
        """)
        package_layout = QVBoxLayout(package_box)
        package_layout.setSpacing(12)
        package_layout.setContentsMargins(20, 20, 20, 20)
        
        # Package title
        package_title = QLabel(f"📦 {package['name']}")
        package_title.setAlignment(Qt.AlignCenter)
        package_title.setStyleSheet("""
            font-size: 12px; 
            font-weight: bold; 
            color: #333333;
        """)
        package_layout.addWidget(package_title)
        
        # Package details
        credits_info = QLabel(f"💰 {package['credits']} Credits")
        credits_info.setAlignment(Qt.AlignCenter)
        credits_info.setStyleSheet("""
            font-size: 12px; 
            color: #28a745;
            font-weight: bold;
        """)
        package_layout.addWidget(credits_info)
        
        amount_info = QLabel(f"💵 ${package['price']:.2f}")
        amount_info.setAlignment(Qt.AlignCenter)
        amount_info.setStyleSheet("""
            font-size: 12px; 
            color: #007bff;
            font-weight: bold;
        """)
        package_layout.addWidget(amount_info)
        
        layout.addWidget(package_box)
        
        # Progress bar with better styling
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # Indeterminate progress
        self.progress.setStyleSheet("""
            QProgressBar {
                border: 2px solid #e0e0e0;
                border-radius: 8px;
                background-color: #ffffff;
                text-align: center;
                font-weight: bold;
                height: 25px;
                margin: 10px;
            }
            QProgressBar::chunk {
                background-color: #007bff;
                border-radius: 6px;
            }
        """)
        layout.addWidget(self.progress)
        
        # Status message
        self.status_label = QLabel("Connecting to payment processor...")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("""
            font-size: 13px; 
            color: #666666;
            font-style: italic;
            margin: 10px;
            padding: 5px;
        """)
        layout.addWidget(self.status_label)
        
        self.setLayout(layout)
    
    def update_status(self, message):
        """Update the status message"""
        self.status_label.setText(message)


class LoginDialog(QDialog):
    """Login dialog for user authentication"""
    
    def __init__(self, auth_handler, parent=None):
        super().__init__(parent)
        self.auth_handler = auth_handler
        self.setWindowTitle("🔐 Login to VisionForge")
        self.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))
        self.setModal(True)
        self.setFixedSize(400, 300)
        
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # Title
        title = QLabel("Welcome to VisionForge")
        title.setStyleSheet("font-size: 14px; font-weight: bold; margin: 10px;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Email input
        email_layout = QHBoxLayout()
        email_layout.addWidget(QLabel("Email:"))
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("Enter your email")
        email_layout.addWidget(self.email_input)
        layout.addLayout(email_layout)
        
        # Password input
        password_layout = QHBoxLayout()
        password_layout.addWidget(QLabel("Password:"))
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("Enter your password")
        password_layout.addWidget(self.password_input)
        layout.addLayout(password_layout)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        register_btn = QPushButton("Register")
        register_btn.clicked.connect(self.show_register)
        register_btn.setToolTip("Open the registration dialog to create a new user account.")
        button_layout.addWidget(register_btn)
        
        button_layout.addStretch()
        
        login_btn = QPushButton("Login")
        login_btn.clicked.connect(self.login)
        login_btn.setToolTip("Login with your email and password to access your account.")
        login_btn.setStyleSheet("""
            QPushButton {
                background-color: #007bff;
                color: white;
                font-weight: bold;
                padding: 4px 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #0056b3;
            }
        """)
        button_layout.addWidget(login_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def login(self):
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        
        if not email or not password:
            QMessageBox.warning(self, "Error", "Please enter both email and password")
            return
        
        success, message = self.auth_handler.login_user(email, password)
        
        if success:
            QMessageBox.information(self, "Success", message)
            self.accept()
        else:
            QMessageBox.critical(self, "Login Failed", message)
    
    def show_register(self):
        dialog = RegisterDialog(self.auth_handler, self)
        if dialog.exec_() == QDialog.Accepted:
            self.accept()


class RegisterDialog(QDialog):
    """Registration dialog for new users"""
    
    def __init__(self, auth_handler, parent=None):
        super().__init__(parent)
        self.auth_handler = auth_handler
        self.setWindowTitle("📝 Register for VisionForge")
        self.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))
        self.setModal(True)
        self.setFixedSize(400, 350)
        
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # Title
        title = QLabel("Create Your Account")
        title.setStyleSheet("font-size: 14px; font-weight: bold; margin: 10px;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Name input
        name_layout = QHBoxLayout()
        name_layout.addWidget(QLabel("Name:"))
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter your name")
        name_layout.addWidget(self.name_input)
        layout.addLayout(name_layout)
        
        # Email input
        email_layout = QHBoxLayout()
        email_layout.addWidget(QLabel("Email:"))
        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("Enter your email")
        email_layout.addWidget(self.email_input)
        layout.addLayout(email_layout)
        
        # Password input
        password_layout = QHBoxLayout()
        password_layout.addWidget(QLabel("Password:"))
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText("Enter your password")
        password_layout.addWidget(self.password_input)
        layout.addLayout(password_layout)
        
        # Confirm password input
        confirm_layout = QHBoxLayout()
        confirm_layout.addWidget(QLabel("Confirm:"))
        self.confirm_input = QLineEdit()
        self.confirm_input.setEchoMode(QLineEdit.Password)
        self.confirm_input.setPlaceholderText("Confirm your password")
        confirm_layout.addWidget(self.confirm_input)
        layout.addLayout(confirm_layout)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        cancel_btn.setToolTip("Cancel registration and close this dialog.")
        button_layout.addWidget(cancel_btn)
        
        button_layout.addStretch()
        
        register_btn = QPushButton("Register")
        register_btn.clicked.connect(self.register)
        register_btn.setToolTip("Create a new user account with the provided information.")
        register_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                font-weight: bold;
                padding: 4px 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        button_layout.addWidget(register_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def register(self):
        name = self.name_input.text().strip()
        email = self.email_input.text().strip()
        password = self.password_input.text().strip()
        confirm = self.confirm_input.text().strip()
        
        if not all([name, email, password, confirm]):
            QMessageBox.warning(self, "Error", "Please fill in all fields")
            return
        
        if password != confirm:
            QMessageBox.warning(self, "Error", "Passwords do not match")
            return
        
        if len(password) < 6:
            QMessageBox.warning(self, "Error", "Password must be at least 6 characters")
            return
        
        success, message = self.auth_handler.register_user(email, password, name)
        
        if success:
            QMessageBox.information(self, "Success", f"{message}\nYou received 10 starter credits!")
            self.accept()
        else:
            QMessageBox.critical(self, "Registration Failed", message)


class CreditPackageDialog(QDialog):
    """Dialog for selecting credit packages"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("💳 Buy Credits")
        self.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))
        self.setModal(True)
        self.setFixedSize(500, 450)
        
        self.selected_package = None
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Title
        title = QLabel("Choose Your Credit Package")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #333; margin-bottom: 10px;")
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Credit packages - Load from stripe_config
        try:
            from stripe_config import get_stripe_config
            config = get_stripe_config()
            packages = config["credit_packages"]
        except ImportError:
            # Fallback packages if config not available
            packages = [
                {"name": "Starter Pack", "credits": 100, "price": 10.00, "description": "Perfect for trying out VisionForge"},
                {"name": "Creator Pack", "credits": 500, "price": 45.00, "description": "Great for regular creators (10% savings)"},
                {"name": "Pro Pack", "credits": 1000, "price": 80.00, "description": "Best value for professionals (20% savings)"},
            ]
        
        self.package_buttons = []
        
        # Create button group for radio buttons (ensures only one can be selected)
        self.button_group = QButtonGroup()
        
        # Create a scroll area for packages
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setMaximumHeight(250)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        
        packages_widget = QWidget()
        packages_layout = QVBoxLayout()
        packages_layout.setSpacing(10)
        
        for i, package in enumerate(packages):
            package_widget = QWidget()
            package_widget.setFixedHeight(80)
            package_layout = QHBoxLayout()
            package_layout.setContentsMargins(15, 10, 15, 10)
            
            # Radio button
            radio = QRadioButton()
            radio.setChecked(i == 0)  # Select first package by default
            radio.toggled.connect(lambda checked, pkg=package: self.select_package(pkg) if checked else None)
            package_layout.addWidget(radio)
            
            # Package info
            info_layout = QVBoxLayout()
            info_layout.setSpacing(5)
            
            # Name and credits
            name_layout = QHBoxLayout()
            name_label = QLabel(f"<b>{package['name']}</b>")
            name_label.setStyleSheet("font-size: 12px; color: #333;")
            credits_label = QLabel(f"{package['credits']} credits")
            credits_label.setStyleSheet("color: #28a745; font-weight: bold; font-size: 12px;")
            name_layout.addWidget(name_label)
            name_layout.addStretch()
            name_layout.addWidget(credits_label)
            info_layout.addLayout(name_layout)
            
            # Price and description in one row
            price_desc_layout = QHBoxLayout()
            price_label = QLabel(f"${package['price']:.2f}")
            price_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #007bff;")
            desc_label = QLabel(package['description'])
            desc_label.setStyleSheet("color: #666; font-size: 12px;")
            price_desc_layout.addWidget(price_label)
            price_desc_layout.addStretch()
            price_desc_layout.addWidget(desc_label)
            info_layout.addLayout(price_desc_layout)
            
            package_layout.addLayout(info_layout)
            package_widget.setLayout(package_layout)
            
            # Style the package widget
            package_widget.setStyleSheet("""
                QWidget {
                    border: 2px solid #e0e0e0;
                    border-radius: 10px;
                    background-color: #fafafa;
                }
                QWidget:hover {
                    border-color: #007bff;
                    background-color: #f0f8ff;
                }
            """)
            
            packages_layout.addWidget(package_widget)
            self.package_buttons.append(radio)
            self.button_group.addButton(radio, i)  # Add to button group with ID
        
        packages_widget.setLayout(packages_layout)
        scroll_area.setWidget(packages_widget)
        layout.addWidget(scroll_area)
        
        # Add some spacing
        layout.addSpacing(10)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(15)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                font-weight: bold;
                padding: 6px 12px;
                border-radius: 6px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #5a6268;
            }
        """)
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        buy_btn = QPushButton("💳 Buy Now")
        buy_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                font-weight: bold;
                padding: 6px 12px;
                border-radius: 6px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        buy_btn.clicked.connect(self.accept)
        button_layout.addWidget(buy_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
        
        # Select first package by default
        self.select_package(packages[0])
    
    def select_package(self, package):
        self.selected_package = package
    
    def get_selected_package(self):
        return self.selected_package


class UsageHistoryDialog(QDialog):
    """Dialog for showing usage history"""
    
    def __init__(self, user_credits, parent=None):
        super().__init__(parent)
        self.user_credits = user_credits
        self.setWindowTitle("📊 Usage History")
        self.setWindowIcon(QIcon('resources/JustMeManIconBoc_.png'))
        self.setModal(True)
        self.setFixedSize(600, 400)
        
        self.setup_ui()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(15)
        layout.setContentsMargins(20, 20, 20, 20)
        
        # Detect if parent is in dark mode by checking its stylesheet
        parent_style = ""
        if self.parent():
            parent_style = self.parent().styleSheet()
        
        is_dark_mode = "background-color: #2b2b2b" in parent_style or "background-color: #1e1e1e" in parent_style
        
        if is_dark_mode:
            # Dark mode styling
            self.setStyleSheet("""
                QDialog {
                    background-color: #2b2b2b;
                    color: #ffffff;
                }
                QLabel {
                    color: #ffffff;
                    background-color: transparent;
                }
                QPushButton {
                    background-color: #404040;
                    color: #ffffff;
                    border: 1px solid #555555;
                    padding: 4px 8px;
                    border-radius: 4px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #505050;
                    border-color: #666666;
                }
                QPushButton:pressed {
                    background-color: #353535;
                }
                QTableWidget {
                    background-color: #3c3c3c;
                    color: #ffffff;
                    border: 1px solid #555555;
                    gridline-color: #555555;
                    selection-background-color: #404040;
                }
                QHeaderView::section {
                    background-color: #404040;
                    color: #ffffff;
                    padding: 8px;
                    border: 1px solid #555555;
                    font-weight: bold;
                }
                QTableWidget::item {
                    padding: 8px;
                    border-bottom: 1px solid #555555;
                }
                QTableWidget::item:selected {
                    background-color: #404040;
                    color: #ffffff;
                }
                QTableWidget::item:alternate {
                    background-color: #353535;
                }
            """)
        else:
            # Light mode styling
            self.setStyleSheet("""
                QDialog {
                    background-color: #ffffff;
                    color: #333333;
                }
                QLabel {
                    color: #333333;
                    background-color: transparent;
                }
                QPushButton {
                    background-color: #f8f9fa;
                    color: #333333;
                    border: 1px solid #dee2e6;
                    padding: 4px 8px;
                    border-radius: 4px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #e9ecef;
                    border-color: #adb5bd;
                }
                QPushButton:pressed {
                    background-color: #dee2e6;
                }
                QTableWidget {
                    background-color: #ffffff;
                    color: #333333;
                    border: 1px solid #dee2e6;
                    gridline-color: #dee2e6;
                    selection-background-color: #e3f2fd;
                }
                QHeaderView::section {
                    background-color: #f8f9fa;
                    color: #333333;
                    padding: 8px;
                    border: 1px solid #dee2e6;
                    font-weight: bold;
                }
                QTableWidget::item {
                    padding: 8px;
                    border-bottom: 1px solid #dee2e6;
                }
                QTableWidget::item:selected {
                    background-color: #e3f2fd;
                    color: #333333;
                }
                QTableWidget::item:alternate {
                    background-color: #f8f9fa;
                }
            """)
        
        # Title and summary
        title = QLabel("📊 Credit Usage History")
        if is_dark_mode:
            title.setStyleSheet("""
                font-size: 20px; 
                font-weight: bold; 
                margin: 10px; 
                color: #ffffff;
                background-color: transparent;
            """)
        else:
            title.setStyleSheet("""
                font-size: 20px; 
                font-weight: bold; 
                margin: 10px; 
                color: #333333;
                background-color: transparent;
            """)
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)
        
        # Summary stats
        summary = self.user_credits.get_usage_summary()
        summary_label = QLabel(summary)
        if is_dark_mode:
            summary_label.setStyleSheet("""
                color: #cccccc; 
                margin: 5px; 
                background-color: #404040;
                padding: 10px;
                border-radius: 5px;
                font-size: 12px;
            """)
        else:
            summary_label.setStyleSheet("""
                color: #666666; 
                margin: 5px; 
                background-color: #f8f9fa;
                padding: 10px;
                border-radius: 5px;
                font-size: 12px;
                border: 1px solid #dee2e6;
            """)
        summary_label.setWordWrap(True)
        layout.addWidget(summary_label)
        
        # Usage table
        from PySide2.QtWidgets import QTableWidget, QTableWidgetItem, QHeaderView
        
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["Time", "Operation", "Size", "Credits Used", "Balance"])
        self.table.setAlternatingRowColors(True)
        
        # Populate table
        self.populate_table()
        
        # Auto-resize columns
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        
        layout.addWidget(self.table)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.setSpacing(10)
        
        export_btn = QPushButton("📄 Export CSV")
        if is_dark_mode:
            export_btn.setStyleSheet("""
                QPushButton {
                    background-color: #28a745;
                    color: #ffffff;
                    border: 1px solid #1e7e34;
                    padding: 5px 10px;
                    border-radius: 5px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #218838;
                    border-color: #1c7430;
                }
            """)
        else:
            export_btn.setStyleSheet("""
                QPushButton {
                    background-color: #28a745;
                    color: #ffffff;
                    border: 1px solid #1e7e34;
                    padding: 5px 10px;
                    border-radius: 5px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #218838;
                    border-color: #1c7430;
                }
            """)
        export_btn.clicked.connect(self.export_csv)
        button_layout.addWidget(export_btn)
        
        button_layout.addStretch()
        
        close_btn = QPushButton("Close")
        if is_dark_mode:
            close_btn.setStyleSheet("""
                QPushButton {
                    background-color: #6c757d;
                    color: #ffffff;
                    border: 1px solid #545b62;
                    padding: 5px 10px;
                    border-radius: 5px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #5a6268;
                    border-color: #4e555b;
                }
            """)
        else:
            close_btn.setStyleSheet("""
                QPushButton {
                    background-color: #6c757d;
                    color: #ffffff;
                    border: 1px solid #545b62;
                    padding: 5px 10px;
                    border-radius: 5px;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #5a6268;
                    border-color: #4e555b;
                }
            """)
        close_btn.clicked.connect(self.accept)
        button_layout.addWidget(close_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def populate_table(self):
        """Populate the table with usage data"""
        usage_log = self.user_credits.usage_log
        
        
        if not usage_log:
            self.table.setRowCount(1)
            no_data_item = QTableWidgetItem("No usage history available")
            self.table.setItem(0, 0, no_data_item)
            # Merge cells for the "no data" message
            self.table.setSpan(0, 0, 1, 5)
            return
        
        # Show last 50 entries
        recent_usage = usage_log[-50:]
        self.table.setRowCount(len(recent_usage))
        
        for i, entry in enumerate(reversed(recent_usage)):  # Most recent first
            timestamp = entry.get("timestamp", "")
            # Format timestamp for display
            try:
                dt = datetime.fromisoformat(timestamp)
                formatted_time = dt.strftime("%Y-%m-%d %H:%M:%S")
            except:
                formatted_time = timestamp
            
            # Create table items with proper styling
            time_item = QTableWidgetItem(formatted_time)
            operation_item = QTableWidgetItem(entry.get("operation", ""))
            size_item = QTableWidgetItem(entry.get("size", ""))
            credits_item = QTableWidgetItem(str(entry.get("credits_used", 0)))
            balance_item = QTableWidgetItem(str(entry.get("remaining_balance", 0)))
            
            self.table.setItem(i, 0, time_item)
            self.table.setItem(i, 1, operation_item)
            self.table.setItem(i, 2, size_item)
            self.table.setItem(i, 3, credits_item)
            self.table.setItem(i, 4, balance_item)
    
    def export_csv(self):
        """Export usage history to CSV"""
        if not self.user_credits.usage_log:
            QMessageBox.information(self, "No Data", "No usage history to export.")
            return
        
        filename, _ = QFileDialog.getSaveFileName(
            self, "Export Usage History", "visionforge_usage.csv", "CSV Files (*.csv)"
        )
        
        if filename:
            try:
                import csv
                with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                    writer = csv.writer(csvfile)
                    writer.writerow(['Timestamp', 'Operation', 'Size', 'Credits Used', 'Remaining Balance'])
                    
                    for entry in self.user_credits.usage_log:
                        writer.writerow([
                            entry.get('timestamp', ''),
                            entry.get('operation', ''),
                            entry.get('size', ''),
                            entry.get('credits_used', 0),
                            entry.get('remaining_balance', 0)
                        ])
                
                QMessageBox.information(self, "Export Complete", f"Usage history exported to {filename}")
            except Exception as e:
                QMessageBox.critical(self, "Export Error", f"Failed to export CSV: {str(e)}")

    def show_login(self):
        """Show login dialog"""
        QMessageBox.information(self, "Login", "Login feature not available in simplified version.")

    def logout_user(self):
        """Logout current user"""
        QMessageBox.information(self, "Logout", "Logout feature not available in simplified version.")

    def update_credit_display(self):
        """Update both credit labels consistently"""
        # Use the gateway credit system instead of old user credits
        gateway_credits = self.get_gateway_credit_balance()
        
        # Update both credit labels as integers
        try:
            credits_int = int(float(gateway_credits))
        except Exception:
            credits_int = gateway_credits
        self.credits_label.setText(f"Credits: {credits_int}")
        if hasattr(self, 'gen_credits_label'):
            self.gen_credits_label.setText(f"Credits: {credits_int}")

    def update_user_interface(self):
        """Update UI based on login status"""
        self.update_credit_display()
        self.setWindowTitle("VisionForge - Image Editor 🎨")

    def handle_gen_error(self, error_msg: str) -> None:
        """Handle errors during image generation"""
        logging.error(f"GUI received generation error: {error_msg}")
        self.update_status(f"❌ Generation failed: {error_msg}", "⚠️")
        QMessageBox.critical(self, "Generation Error", f"An error occurred during generation: {error_msg}")
        self.gen_generation_finished()

    def show_startup_setup_dialog(self) -> None:
        """Show dialog for initial setup completion"""
        msg = QMessageBox(self)
        msg.setWindowTitle("🚀 Initial Setup Required")
        msg.setText("Welcome to VisionForge! Before generating your first image, please complete the setup:")
        msg.setInformativeText(
            "1. Enter your VisionForge API key in the Generation tab\n"
            "2. Click 'Test Connection' to verify your setup\n"
            "3. Save your configuration\n\n"
            "This ensures proper credit tracking and connection stability."
        )
        msg.setIcon(QMessageBox.Information)
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec_()

    def show_connection_required_dialog(self) -> None:
        """Show dialog requiring connection test"""
        msg = QMessageBox(self)
        msg.setWindowTitle("🔗 Connection Test Required")
        msg.setText("Please test your VisionForge connection before generating images:")
        msg.setInformativeText(
            "1. Make sure your API key is entered\n"
            "2. Click 'Test Connection' in the Generation tab\n"
            "3. Wait for successful connection confirmation\n\n"
            "This ensures your setup is working correctly."
        )
        msg.setIcon(QMessageBox.Warning)
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec_()

class FallbackUrlsDialog(QDialog):
    """Dialog for managing fallback gateway URLs"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("🔗 Manage Fallback URLs")
        self.setModal(True)
        self.resize(600, 400)
        self.setup_ui()
        self.load_urls()
    
    def setup_ui(self):
        layout = QVBoxLayout()
        
        # Title
        title_label = QLabel("Fallback Gateway URLs")
        title_label.setStyleSheet("font-size: 12px; font-weight: bold; margin-bottom: 10px;")
        layout.addWidget(title_label)
        
        # Description
        desc_label = QLabel("Add backup gateway URLs that will be used when the primary gateway is unavailable.")
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet("color: #666; margin-bottom: 15px;")
        layout.addWidget(desc_label)
        
        # URL list
        list_label = QLabel("Current Fallback URLs:")
        list_label.setStyleSheet("font-weight: bold;")
        layout.addWidget(list_label)
        
        self.url_list = QListWidget()
        # Theme-aware list colors
        is_dark = bool(getattr(self, 'is_dark_theme', True))
        list_css_dark = """
            QListWidget { border: 1px solid #404040; border-radius: 5px; padding: 5px; background-color: #2a2a2a; color: #ffffff; }
            QListWidget::item { padding: 5px; border-bottom: 1px solid #3a3a3a; }
            QListWidget::item:selected { background-color: #0078d4; color: #ffffff; }
        """
        list_css_light = """
            QListWidget { border: 1px solid #ccc; border-radius: 5px; padding: 5px; background-color: #f9f9f9; color: #000000; }
            QListWidget::item { padding: 5px; border-bottom: 1px solid #eee; }
            QListWidget::item:selected { background-color: #0078d4; color: white; }
        """
        self.url_list.setStyleSheet(list_css_dark if is_dark else list_css_light)
        layout.addWidget(self.url_list)
        
        # Add URL section
        add_layout = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("Enter gateway URL (e.g., https://api.runpod.ai/v2/qwen-image-edit/run")
        input_css_dark = """
            QLineEdit { border: 1px solid #404040; border-radius: 5px; padding: 8px; font-size: 12px; background-color: #2a2a2a; color: #ffffff; }
        """
        input_css_light = """
            QLineEdit { border: 1px solid #ccc; border-radius: 5px; padding: 8px; font-size: 12px; background-color: #ffffff; color: #000000; }
        """
        self.url_input.setStyleSheet(input_css_dark if is_dark else input_css_light)
        add_layout.addWidget(self.url_input)
        
        add_btn = QPushButton("➕ Add URL")
        add_btn.setToolTip("Add a new fallback gateway URL to the list. This URL will be used if the primary gateway is unavailable.")
        add_btn.setStyleSheet("""
            QPushButton {
                background-color: #28a745;
                color: white;
                border: none;
                padding: 8px 24px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #218838;
            }
        """)
        add_btn.clicked.connect(self.add_url)
        add_layout.addWidget(add_btn)
        
        layout.addLayout(add_layout)
        
        # Remove URL section
        remove_layout = QHBoxLayout()
        remove_btn = QPushButton("🗑️ Remove Selected")
        remove_btn.setToolTip("Remove the selected fallback URL from the list. Select a URL in the list first.")
        remove_btn.setStyleSheet("""
            QPushButton {
                background-color: #dc3545;
                color: white;
                border: none;
                padding: 8px 24px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #c82333;
            }
        """)
        remove_btn.clicked.connect(self.remove_url)
        remove_layout.addWidget(remove_btn)
        
        test_btn = QPushButton("🔍 Test Selected")
        test_btn.setToolTip("Test the selected fallback URL to verify it's working correctly. Select a URL in the list first.")
        test_btn.setStyleSheet("""
            QPushButton {
                background-color: #17a2b8;
                color: white;
                border: none;
                padding: 8px 24px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #138496;
            }
        """)
        test_btn.clicked.connect(self.test_url)
        remove_layout.addWidget(test_btn)
        
        layout.addLayout(remove_layout)
        
        # Buttons
        button_layout = QHBoxLayout()
        button_layout.addStretch()
        
        save_btn = QPushButton("💾 Save")
        save_btn.setToolTip("Save the current list of fallback URLs for future use.")
        save_btn.setStyleSheet("""
            QPushButton {
                background-color: #007bff;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0056b3;
            }
        """)
        save_btn.clicked.connect(self.save_urls)
        button_layout.addWidget(save_btn)
        
        cancel_btn = QPushButton("❌ Cancel")
        cancel_btn.setToolTip("Cancel changes and close this dialog without saving.")
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #6c757d;
                color: white;
                border: none;
                padding: 10px 20px;
                border-radius: 5px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #545b62;
            }
        """)
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)
        
        layout.addLayout(button_layout)
        self.setLayout(layout)
    
    def load_urls(self):
        """Load URLs from the client's fallback list"""
        # This will be set by the parent when showing the dialog
        pass
    
    def set_urls(self, urls):
        """Set the URLs to display"""
        self.url_list.clear()
        for url in urls:
            self.url_list.addItem(url)
    
    def add_url(self):
        """Add a new URL to the list"""
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "Invalid URL", "Please enter a valid URL")
            return
        
        if not url.startswith(('http://', 'https://')):
            QMessageBox.warning(self, "Invalid URL", "URL must start with http:// or https://")
            return
        
        if url in [self.url_list.item(i).text() for i in range(self.url_list.count())]:
            QMessageBox.warning(self, "Duplicate URL", "This URL is already in the list")
            return
        
        self.url_list.addItem(url)
        self.url_input.clear()
    
    def remove_url(self):
        """Remove selected URL from the list"""
        current_row = self.url_list.currentRow()
        if current_row >= 0:
            self.url_list.takeItem(current_row)
        else:
            QMessageBox.warning(self, "No Selection", "Please select a URL to remove")
    
    def test_url(self):
        """Test the selected URL"""
        current_row = self.url_list.currentRow()
        if current_row < 0:
            QMessageBox.warning(self, "No Selection", "Please select a URL to test")
            return
        
        url = self.url_list.item(current_row).text()
        try:
            import requests
            response = requests.get(f"{url}/health", timeout=5)
            response.raise_for_status()
            QMessageBox.information(self, "Test Result", f"✅ URL is working: {url}")
        except Exception as e:
            QMessageBox.warning(self, "Test Result", f"❌ URL failed: {str(e)}")
    
    def save_urls(self):
        """Save URLs to configuration file"""
        try:
            import json
            urls = [self.url_list.item(i).text() for i in range(self.url_list.count())]
            
            config = {"urls": urls}
            with open("fallback_urls.json", 'w') as f:
                json.dump(config, f, indent=2)
            
            QMessageBox.information(self, "Success", "Fallback URLs saved successfully!")
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save URLs: {str(e)}")


def main() -> None:
    main_logger.info("Starting VisionForge v1.1 - AI Image Editor & Generator")
    main_logger.info(f"Logging configuration: Level={args.log_level}, File={log_to_file}, Console={log_to_console}")
    
    app = QApplication(sys.argv)
    app.setApplicationName("VisionForge")
    app.setApplicationVersion("1.1")
    
    main_logger.info("Initializing GUI components...")
    window = QwenImageEditGUI()
    window.show()
    
    main_logger.info("VisionForge application started successfully")
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
