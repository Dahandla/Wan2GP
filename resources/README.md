# 🎨 VisionForge v1.1 - AI Image Editor & Generator

![VisionForge Main Interface](VisionForgeScreenShotMain.png)

**Created by: Andre' L. Dickinson**  
**Copyright (C) C:\code>_Studio**  
**September 20, 2025, Version 1.1**

---

## 📋 Table of Contents

- [Overview](#overview)
- [Features](#features)
- [System Requirements](#system-requirements)
- [Installation](#installation)
- [Quick Start Guide](#quick-start-guide)
- [Configuration](#configuration)
- [Usage Guide](#usage-guide)
- [API Integration](#api-integration)
- [Credit System](#credit-system)
- [Troubleshooting](#troubleshooting)
- [Support & Contact](#support--contact)
- [License](#license)

---

## 🌟 Overview

VisionForge is a powerful, user-friendly AI-powered image editing and generation application that brings cutting-edge artificial intelligence to your creative workflow. Built with Python and PySide2, it provides an intuitive graphical interface for both image generation and editing using state-of-the-art AI models.

### Key Highlights
- **AI-Powered**: Uses advanced Qwen-Image models for generation and editing
- **User-Friendly**: Intuitive drag-and-drop interface with helpful tooltips
- **Professional**: Credit-based system with secure payment processing
- **Integrated**: Google Drive support and comprehensive workflow management
- **Customizable**: Multiple themes, connection modes, and advanced parameters

---

## ✨ Features

### 🎨 **Image Generation**
- **Text-to-Image**: Generate stunning images from text descriptions
- **Advanced Parameters**: Control CFG scale, inference steps, seed values
- **Multiple Sizes**: Support for various image dimensions
- **Safety Features**: Built-in safety checker for content moderation

### 🖊️ **Image Editing**
- **Prompt-Based Editing**: Edit existing images using natural language
- **Drag & Drop**: Easy image input with drag-and-drop support
- **Real-Time Preview**: See results as they're generated
- **High Quality**: Professional-grade output resolution

### ☁️ **Cloud Integration**
- **Google Drive**: Seamless cloud storage integration
- **Auto-Upload**: Automatic image hosting for easy sharing
- **Secure Access**: OAuth2 authentication for data protection

### 💳 **Credit System**
- **Flexible Pricing**: Pay-per-use credit system
- **Multiple Payment Methods**: PayPal, Stripe, bank transfer options
- **Usage Tracking**: Detailed credit usage history and analytics
- **Institutional Support**: Special pricing for organizations

### 🎯 **Advanced Features**
- **Cross-Tab Workflow**: Generate → Edit seamless workflow
- **Audio Input**: Voice-to-text prompt generation
- **Theme Support**: Light and dark themes
- **Connection Modes**: Gateway, Direct API, and VisionForge Server modes
- **Fallback System**: Automatic failover for reliable service

---

## 💻 System Requirements

### **Minimum Requirements**
- **OS**: Windows 10/11, macOS 10.14+, or Linux (Ubuntu 18.04+)
- **Python**: 3.8 or higher
- **RAM**: 4GB minimum, 8GB recommended
- **Storage**: 2GB free space
- **Internet**: Stable connection for API access

### **Recommended Specifications**
- **OS**: Windows 11 or macOS 12+
- **Python**: 3.10 or higher
- **RAM**: 16GB or more
- **Storage**: 10GB+ free space
- **GPU**: NVIDIA GPU with CUDA support (optional, for local processing)

---

## 🚀 Installation

### **Method 1: Direct Download**
1. Download the latest release from [GitHub](https://github.com/Dahandla/VisionForge)
2. Extract the archive to your desired location
3. Navigate to the extracted folder
4. Run `python VisionForge.py`

### **Method 2: From Source**
```bash
# Clone the repository
git clone https://github.com/Dahandla/VisionForge.git
cd VisionForge

# Install dependencies
pip install -r requirements.txt

# Run the application
python VisionForge.py
```

### **Method 3: Virtual Environment (Recommended)**
```bash
# Create virtual environment
python -m venv visionforge_env

# Activate environment
# Windows:
visionforge_env\Scripts\activate
# macOS/Linux:
source visionforge_env/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run application
python VisionForge.py
```

---

## 🏃‍♂️ Quick Start Guide

### **1. First Launch**
1. **Start the application** by running `python VisionForge.py`
2. **Complete initial setup** when prompted
3. **Enter your API key** in the Generation tab
4. **Test connection** to verify your setup
5. **Start creating!**

### **2. Generate Your First Image**
1. Switch to the **🎨 Image Generate** tab
2. Enter a descriptive prompt (e.g., "A majestic mountain landscape at sunset")
3. Adjust parameters if desired (size, CFG scale, etc.)
4. Click **🎨 Generate Image**
5. Wait for processing and view your creation!

### **3. Edit an Image**
1. Switch to the **🖊️ Image Edit** tab
2. Drag and drop an image or click to select one
3. Enter an edit prompt (e.g., "Make it look like a painting")
4. Click **🖊️ Edit Image**
5. Download or save your edited image

---

## ⚙️ Configuration

### **API Setup**
1. **Get API Key**: Obtain your VisionForge API key from the service provider
2. **Enter Credentials**: Go to Generation tab → VisionForge Configuration
3. **Set Endpoint**: Use the default endpoint or enter your custom one
4. **Test Connection**: Click "🔍 Test Connection" to verify setup
5. **Save Configuration**: Click "💾 Save Key" to store securely

### **Connection Modes**
- **Gateway Mode**: Uses local gateway server (default)
- **Direct API**: Direct connection to API endpoints
- **VisionForge Server**: Custom server configuration

### **Google Drive Integration**
1. Go to **⚙️ Settings** → **🔧 Google Drive Setup**
2. Follow the OAuth2 authentication process
3. Select your preferred folder for image storage
4. Enable auto-upload for seamless workflow

### **Theme Customization**
- **Dark Theme**: Default professional dark interface
- **Light Theme**: Clean light interface
- **Toggle**: Use the theme toggle button in the status bar

---

## 📖 Usage Guide

### **Image Generation Workflow**

#### **Basic Generation**
1. **Enter Prompt**: Describe what you want to create
2. **Set Parameters**:
   - **Size**: Choose from preset dimensions or custom
   - **CFG Scale**: Controls prompt adherence (4.0-7.0 recommended)
   - **Steps**: Inference steps (20-50 recommended)
   - **Seed**: For reproducible results (-1 for random)
3. **Generate**: Click the generate button and wait
4. **Save**: Download or save to your preferred location

#### **Advanced Generation**
- **Negative Prompts**: Specify what you don't want
- **Safety Checker**: Enable/disable content moderation
- **Custom Dimensions**: Set specific width and height
- **Seed Control**: Use specific seeds for consistent results

### **Image Editing Workflow**

#### **Basic Editing**
1. **Load Image**: Drag, drop, or click to select
2. **Enter Edit Prompt**: Describe the changes you want
3. **Adjust Settings**: Similar to generation parameters
4. **Process**: Click edit and wait for results
5. **Save**: Download the edited image

#### **Advanced Editing**
- **Preserve Original**: Keep original image characteristics
- **Style Transfer**: Change artistic style
- **Object Addition/Removal**: Add or remove specific elements
- **Color Adjustments**: Modify colors and lighting

### **Credit Management**

#### **Purchasing Credits**
1. Go to **💳 Credits** → **🛒 Buy Credits**
2. Choose your package:
   - **Starter**: 10 credits - $5
   - **Professional**: 50 credits - $20
   - **Enterprise**: 200 credits - $75
3. Select payment method (PayPal, Stripe, etc.)
4. Complete payment process
5. Credits are automatically added to your account

#### **Credit Usage**
- **Image Generation**: 1 credit per image
- **Image Editing**: 1 credit per edit
- **Usage Tracking**: View detailed history in Credits menu
- **Balance Monitoring**: Real-time credit balance display

---

## 🔌 API Integration

### **Supported APIs**
- **Qwen-Image T2I**: Text-to-image generation
- **Qwen-Image-Edit**: Image editing and manipulation
- **VisionForge Gateway**: Unified API access
- **Custom Endpoints**: Support for custom server configurations

### **API Configuration**
```python
# Example API configuration
endpoint_url = "http://xlqksjfue89axx-9090.proxy.runpod.net"
api_key = "your_api_key_here"
```

### **Rate Limits**
- **Standard**: 10 requests per minute
- **Premium**: 50 requests per minute
- **Enterprise**: Custom limits available

---

## 💰 Credit System

### **Pricing Structure**
| Package | Credits | Price | Price per Credit |
|---------|---------|-------|------------------|
| Starter | 10 | $5.00 | $0.50 |
| Professional | 50 | $20.00 | $0.40 |
| Enterprise | 200 | $75.00 | $0.375 |
| Custom | Variable | Contact | Negotiable |

### **Payment Methods**
- **PayPal**: Instant processing
- **Stripe**: Credit card support
- **Bank Transfer**: For large purchases
- **Invoice**: For enterprise customers

### **Usage Tracking**
- **Real-time Balance**: Always visible in the interface
- **Usage History**: Detailed logs of all operations
- **Export Data**: CSV export for accounting
- **Usage Analytics**: Insights into your creative workflow

---

## 🔧 Troubleshooting

### **Common Issues**

#### **Connection Problems**
- **Issue**: "Failed to connect" error
- **Solution**: Check internet connection and API key validity
- **Prevention**: Use "Test Connection" before generating

#### **Credit Issues**
- **Issue**: "Insufficient credits" message
- **Solution**: Purchase more credits or check balance
- **Prevention**: Monitor credit usage regularly

#### **Image Loading Problems**
- **Issue**: Images not displaying
- **Solution**: Check file format (PNG, JPG supported)
- **Prevention**: Use supported image formats

#### **Performance Issues**
- **Issue**: Slow processing
- **Solution**: Check internet speed and server load
- **Prevention**: Use optimal connection settings

### **Error Codes**
- **E001**: Invalid API key
- **E002**: Insufficient credits
- **E003**: Connection timeout
- **E004**: Invalid image format
- **E005**: Server error

### **Getting Help**
1. Check this README for common solutions
2. Use the **📚 Help Documentation** in the app
3. Contact support via email
4. Visit the GitHub repository for updates

---

## 📞 Support & Contact

### **Technical Support**
- **Email**: saraintelai@gmail.com
- **GitHub**: [https://github.com/Dahandla/VisionForge](https://github.com/Dahandla/VisionForge)
- **Documentation**: Built-in help system

### **Business Inquiries**
- **Enterprise Support**: Contact for custom solutions
- **Partnership Opportunities**: Available for collaboration
- **Custom Development**: Tailored solutions available

### **Community**
- **GitHub Issues**: Report bugs and request features
- **Discussions**: Community support and tips
- **Updates**: Stay informed about new releases

---

## 📄 License

**Copyright (C) C:\code>_Studio**  
**All Rights Reserved**

This software is protected by trademark and other pending or existing intellectual property rights in the United States and other countries/regions.

**Proprietary and Confidential**  
**Written by Andre' L. Dickinson**

### **Usage Terms**
- **Personal Use**: Free for individual users
- **Commercial Use**: Requires appropriate licensing
- **Redistribution**: Not permitted without authorization
- **Modification**: Source code modifications require permission

### **Disclaimer**
This software is provided "as is" without warranty of any kind. The authors and copyright holders shall not be liable for any damages arising from the use of this software.

---

## 🙏 Acknowledgments

- **AI Model Providers**: Qwen team for the powerful image models
- **Open Source Community**: For the excellent libraries and tools
- **Beta Testers**: For valuable feedback and testing
- **Contributors**: Everyone who has helped improve VisionForge

---

## 🔄 Version History

### **v1.1 (September 20, 2025)**
- ✅ Enhanced startup funnel with connection verification
- ✅ Updated branding from RunPod to VisionForge
- ✅ Added GitHub repository integration
- ✅ Improved credit system and payment processing
- ✅ Enhanced Google Drive integration
- ✅ Added comprehensive help documentation
- ✅ Improved error handling and user feedback

### **v1.0 (Initial Release)**
- 🎨 Basic image generation and editing
- 💳 Credit system implementation
- ☁️ Google Drive integration
- 🎯 Core functionality and UI

---

## 🚀 Future Roadmap

### **Upcoming Features**
- **Batch Processing**: Multiple image generation/editing
- **Style Presets**: Pre-configured artistic styles
- **API Improvements**: Enhanced performance and reliability
- **Mobile Support**: iOS and Android applications
- **Advanced Analytics**: Detailed usage insights
- **Plugin System**: Third-party extension support

### **Long-term Goals**
- **AI Model Updates**: Integration with latest models
- **Cloud Processing**: Server-side processing options
- **Collaboration Tools**: Team and project management
- **Enterprise Features**: Advanced security and compliance

---

**Thank you for using VisionForge! 🎨**

*For the latest updates and support, visit [https://github.com/Dahandla/VisionForge](https://github.com/Dahandla/VisionForge)*
