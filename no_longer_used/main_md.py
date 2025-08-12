"""
Integrated Article Processor v3.0
=================================
Scientific Article Scraper, Summarizer & News Evaluator

Main functionality:
1. DOI resolution and article scraping (HTML/PDF)
2. LLM-based popularization of scientific content  
3. News value assessment for communication departments
"""

# ==================== IMPORTS ====================
import requests
import time
import re
import os
from urllib.parse import urlparse
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# ==================== CONSTANTS ====================
# Publisher DOI prefixes
PUBLISHER_PREFIXES = {
    '10.1038': 'Nature',
    '10.1016': 'Elsevier (ScienceDirect)',
    '10.1109': 'IEEE',
    '10.1007': 'Springer',
    '10.1371': 'PLOS',
    '10.3390': 'MDPI',
    '10.1080': 'Taylor & Francis',
    '10.1002': 'Wiley',
    '10.1093': 'Oxford University Press',
    '10.1177': 'SAGE',
    '10.3389': 'Frontiers'
}

# Direct URL patterns for publishers
PUBLISHER_URL_PATTERNS = {
    '10.1038': "https://www.nature.com/articles/{suffix}",
    '10.1016': "https://www.sciencedirect.com/science/article/pii/{suffix}",
    '10.1109': "https://ieeexplore.ieee.org/document/{suffix}/",
    '10.1007': "https://link.springer.com/article/{doi}",
    '10.1371': "https://journals.plos.org/plosone/article?id={doi}",
    '10.3390': "https://www.mdpi.com/{suffix}",
    '10.1080': "https://www.tandfonline.com/doi/full/{doi}",
    '10.1002': "https://onlinelibrary.wiley.com/doi/{doi}",
    '10.1093': "https://academic.oup.com/search-results?q={doi}",
    '10.1177': "https://journals.sagepub.com/doi/{doi}",
    '10.3389': "https://www.frontiersin.org/articles/{doi}/full",
    '10.1145': "https://dl.acm.org/doi/{doi}"
}

# Default LLM models to try
DEFAULT_LLM_MODELS = [
    "gpt-4.1-2025-04-14",
    "claude-haiku-3.5",
    "claude-sonnet-3.7",
    "gpt-4.5-preview",
    "claude-sonnet-4",
    "o1"
]

# PDF detection patterns
PDF_INDICATORS = ['/pdf/', 'filetype=pdf', 'download=pdf', '.pdf?', '.pdf']

# Navigation/noise patterns to skip
SKIP_PATTERNS = [
    'Skip to main content', 'Log in', 'Menu', 'Download PDF',
    'Cookie', 'Your privacy choices', '© 202', 'Search by',
    'Navigation', 'Find a journal', 'Subscribe', 'Sign up for alerts',
    'RSS feed', 'About the journal', 'Publish with us',
    'Editorial policies', 'Contact', 'Terms & Conditions',
    'Privacy Policy', 'Advertisement', 'Similar content being viewed',
    'Explore all metrics', 'Share this article', 'Get shareable link',
    'Thank you for visiting', 'browser version with limited support'
]

# Bad content indicators
BAD_CONTENT_INDICATORS = [
    'redirecting', 'access denied', 'forbidden', 'not found',
    'error 404', 'error 403', 'please enable javascript', 'loading...'
]

# IEEE-specific content selectors
IEEE_CONTENT_SELECTORS = [
    '.abstract-text', '.abstract-content', '.article-content',
    '.document-main-content', '#article', '.col-24-24',
    '[data-test-id="abstract-content"]', '.abstract', '.document-content'
]

# Configuration
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
SCRAPING_DELAY = 5  # seconds between DOIs
MIN_VALID_HTML_LENGTH = 100
MAX_LLM_TOKENS = 2000

# ==================== MAIN CLASS ====================
class IntegratedArticleProcessor:
    """
    Integrated processor for scientific articles
    Combines scraping, summarization, and news evaluation
    """
    
    def __init__(self, models_to_try=None):
        """Initialize the integrated processor with both scraping and summarizing capabilities"""
        print("🚀 Initializing Integrated Article Processor")
        print("=" * 50)
        
        # Load environment variables
        load_dotenv()
        
        # Initialize components
        self._setup_scraper()
        self._setup_directories()
        self._setup_summarizer(models_to_try)
        
        print("✅ Initialization complete!\n")
    
    # ==================== SETUP METHODS ====================
    def _setup_scraper(self):
        """Initialize HTTP session for scraping"""
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        })
    
    def _setup_directories(self):
        """Create output directories"""
        self.scraped_dir = Path("scraped_html")
        self.scraped_dir.mkdir(exist_ok=True)
        
        self.summaries_dir = Path("summaries")
        self.summaries_dir.mkdir(exist_ok=True)
    
    def _setup_summarizer(self, models_to_try):
        """Initialize LLM configuration"""
        self.models_to_try = models_to_try or DEFAULT_LLM_MODELS
        self.working_model = None
        self.max_tokens = MAX_LLM_TOKENS
        
        # Set LiteLLM configuration from environment
        if os.getenv('LITELLM_BASE_URL'):
            os.environ['LITELLM_BASE_URL'] = os.getenv('LITELLM_BASE_URL')
        
        if os.getenv('LITELLM_API_KEY'):
            os.environ['LITELLM_API_KEY'] = os.getenv('LITELLM_API_KEY')
        
        # Verify configuration
        print(f"🔧 LiteLLM Base URL: {os.getenv('LITELLM_BASE_URL', 'Not set')}")
        print(f"🔧 LiteLLM API Key: {'Set' if os.getenv('LITELLM_API_KEY') else 'Not set'}")
        print(f"🤖 Models to try: {', '.join(self.models_to_try)}")
        
        # Test models and find the first working one
        self.working_model = self._find_working_model()
    
    # ==================== DOI RESOLUTION METHODS ====================
    def identify_publisher(self, doi):
        """Identify publisher from DOI"""
        print(f"🔍 Identifying publisher for DOI: {doi}")
        
        for prefix, publisher in PUBLISHER_PREFIXES.items():
            if doi.startswith(prefix):
                print(f"✅ Identified publisher: {publisher}")
                return publisher
        
        print("❓ Unknown publisher - will try generic approach")
        return "Unknown"
    
    def get_publisher_url(self, doi):
        """Get the publisher URL - try direct construction if DOI resolver fails"""
        print(f"🌐 Getting publisher URL for DOI...")
        
        # First try DOI resolver
        doi_url = f"https://doi.org/{doi}"
        print(f"📍 Trying DOI resolver: {doi_url}")
        
        try:
            response = self.session.get(doi_url, timeout=15, allow_redirects=True)
            
            if response.status_code == 200:
                final_url = response.url
                publisher_domain = urlparse(final_url).netloc
                print(f"✅ DOI resolver worked: {publisher_domain}")
                print(f"🔗 Final URL: {final_url}")
                return final_url
            else:
                print(f"⚠️  DOI resolver failed ({response.status_code}) - trying direct URL construction...")
                return self._construct_direct_url(doi)
                
        except Exception as e:
            print(f"⚠️  DOI resolver error: {e}")
            print("🔄 Trying direct URL construction...")
            return self._construct_direct_url(doi)
    
    def _construct_direct_url(self, doi):
        """Construct direct publisher URLs when DOI resolver is blocked"""
        print(f"🔧 Constructing direct URL for: {doi}")
        
        if '/' not in doi:
            print("❌ Invalid DOI format")
            return None
        
        prefix, suffix = doi.split('/', 1)
        
        # Process suffix for certain publishers
        if prefix == '10.1016':
            suffix = suffix.replace('.', '').replace('/', '')
        elif prefix == '10.1109':
            suffix = suffix.split('.')[-1]
        
        # Try to find matching pattern
        for pattern_prefix, url_template in PUBLISHER_URL_PATTERNS.items():
            if prefix == pattern_prefix:
                constructed_url = url_template.format(doi=doi, suffix=suffix)
                print(f"✅ Constructed URL: {constructed_url}")
                return constructed_url
        
        # Fallback
        print(f"⚠️  No specific pattern for {prefix}, using generic approach")
        return f"https://www.{prefix.replace('.', '')}.com/article/{suffix}"
    
    # ==================== SCRAPING METHODS ====================
    def scrape_page(self, url):
        """Scrape the HTML content from the publisher page"""
        print(f"📄 Scraping content from: {url}")
        
        # Check if URL points to PDF
        if self._is_pdf_url(url):
            print("📄 URL points to PDF - switching to PDF processing...")
            return self._handle_pdf_url(url)
        
        # Try multiple scraping strategies
        strategies = [self._scrape_with_session_cookies]
        
        # Skip direct to Selenium for IEEE
        if 'ieee' not in url.lower():
            strategies.append(self._scrape_with_selenium_fallback)
        else:
            print("🎯 IEEE detected - using Selenium directly")
            strategies = [self._scrape_with_selenium_fallback]
        
        for i, strategy in enumerate(strategies):
            try:
                print(f"🔄 Trying scraping strategy {i+1}/{len(strategies)}")
                html_content = strategy(url)
                
                # Check if we got PDF content instead of HTML
                if html_content and self._is_pdf_content(html_content):
                    print("📄 Received PDF content instead of HTML - processing as PDF...")
                    pdf_result = self._handle_pdf_content(html_content)
                    if pdf_result and len(pdf_result) > 1000:
                        print("✅ PDF processing successful")
                        return pdf_result
                
                # Check if PDF was already processed
                if html_content and html_content.startswith("# PDF Content"):
                    print("✅ PDF content already processed")
                    return html_content
                
                if self._is_good_html_content(html_content):
                    print(f"✅ Strategy {i+1} successful")
                    return html_content
                else:
                    print(f"⚠️  Strategy {i+1} got poor content, trying next...")
                    
            except Exception as e:
                print(f"❌ Strategy {i+1} failed: {e}")
                continue
        
        print("❌ All scraping strategies failed")
        return None
    
    def _is_pdf_url(self, url):
        """Check if URL likely points to PDF"""
        if url.lower().endswith('.pdf'):
            return True
        return any(indicator in url.lower() for indicator in PDF_INDICATORS)
    
    def _scrape_with_session_cookies(self, url):
        """Enhanced scraping with better browser mimicking"""
        from urllib.parse import urlparse
        
        # Check for PDF first
        if self._is_pdf_url(url):
            print("🔍 URL suggests PDF content - requesting as binary")
            try:
                response = self.session.get(url, timeout=30, stream=True)
                content_type = response.headers.get('content-type', '')
                
                if 'pdf' in content_type.lower():
                    print("📄 Confirmed PDF via binary request")
                    return self._handle_pdf_content(response.content)
                    
            except Exception as e:
                print(f"⚠️  Binary request failed: {e}, trying normal request")
        
        # Get cookies from homepage first
        parsed_url = urlparse(url)
        domain = parsed_url.netloc
        home_url = f"https://{domain}"
        
        print(f"🏠 Getting cookies from homepage: {home_url}")
        try:
            self.session.get(home_url, timeout=15)
            time.sleep(2)
        except:
            print("⚠️  Couldn't get homepage, continuing anyway...")
        
        # Enhanced headers
        headers = {
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': 'https://www.google.com/',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'cross-site',
            'Sec-Fetch-User': '?1',
            'Cache-Control': 'max-age=0',
        }
        
        # Make request
        response = self.session.get(url, headers=headers, timeout=30, allow_redirects=True)
        
        print(f"📊 Response status: {response.status_code}")
        print(f"📊 Content length: {len(response.text)} characters")
        
        if response.status_code == 200:
            # Check if we got PDF
            content_type = response.headers.get('content-type', '')
            if 'pdf' in content_type.lower():
                print("📄 Received PDF content via regular request")
                return self._handle_pdf_content(response.content)
            
            return response.text
        else:
            print(f"❌ Bad status code: {response.status_code}")
            return None
    
    def _scrape_with_selenium_fallback(self, url):
        """Fallback using Selenium for JavaScript-heavy pages"""
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC
            from selenium.common.exceptions import TimeoutException
            
            print("🤖 Using Selenium fallback for JavaScript content...")
            
            # Setup Chrome options
            options = Options()
            options.add_argument('--headless')
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
            options.add_argument('--disable-gpu')
            options.add_argument('--window-size=1920,1080')
            options.add_argument('--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36')
            
            # IEEE-specific options
            if 'ieee' in url.lower():
                print("🎯 Applying IEEE-specific settings...")
                options.add_argument('--disable-blink-features=AutomationControlled')
                options.add_experimental_option("excludeSwitches", ["enable-automation"])
                options.add_experimental_option('useAutomationExtension', False)
                options.add_argument('--disable-extensions')
                options.add_argument('--disable-plugins')
                options.add_argument('--disable-images')
            
            driver = webdriver.Chrome(options=options)
            
            # IEEE-specific: Hide automation
            if 'ieee' in url.lower():
                driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            try:
                print(f"📱 Loading page: {url}")
                driver.get(url)
                
                # Special handling for IEEE
                if 'ieee' in url.lower():
                    print("⏳ Waiting for IEEE content to load...")
                    time.sleep(12)
                    
                    wait = WebDriverWait(driver, 20)
                    
                    # Try IEEE-specific selectors
                    content_found = False
                    for selector in IEEE_CONTENT_SELECTORS:
                        try:
                            element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
                            if element and len(element.text.strip()) > 100:
                                print(f"✅ Found IEEE content with selector: {selector}")
                                content_found = True
                                break
                        except:
                            continue
                    
                    if not content_found:
                        print("🔄 No specific selectors worked, waiting more...")
                        time.sleep(10)
                else:
                    # Generic waiting
                    wait = WebDriverWait(driver, 10)
                    wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
                    time.sleep(5)
                
                html_content = driver.page_source
                print(f"✅ Selenium got {len(html_content)} characters")
                
                return html_content
                
            finally:
                driver.quit()
                
        except ImportError:
            print("❌ Selenium not installed. Install with: pip install selenium")
            return None
        except Exception as e:
            print(f"❌ Selenium failed: {e}")
            return None
    
    def _is_good_html_content(self, html_content):
        """Check if the scraped HTML content looks good"""
        if not html_content or len(html_content) < MIN_VALID_HTML_LENGTH:
            return False
        
        content_lower = html_content.lower()
        
        # Check for bad indicators
        for indicator in BAD_CONTENT_INDICATORS:
            if indicator in content_lower and len(html_content) < 5000:
                print(f"⚠️  Detected bad content indicator: {indicator}")
                return False
        
        # IEEE-specific validation
        if 'ieee' in content_lower:
            ieee_indicators = ['abstract', 'document', 'article', 'author', 'citation',
                             'doi:', 'published in', 'keywords', 'references']
            found = sum(1 for ind in ieee_indicators if ind in content_lower)
            
            if found < 3 and len(html_content) < 60000:
                print(f"⚠️  IEEE page appears to be navigation only ({found} indicators)")
                return False
        
        # Basic validation
        return len(html_content) > 1000 and '<html' in content_lower
    
    # ==================== PDF HANDLING METHODS ====================
    def _is_pdf_content(self, content):
        """Check if content is PDF binary data"""
        if not content:
            return False
        
        if isinstance(content, str):
            return content.startswith('%PDF-') or ('stream' in content[:100] and len(content) < 1000)
        elif isinstance(content, bytes):
            return content.startswith(b'%PDF-')
        
        return False
    
    def _handle_pdf_url(self, url):
        """Handle URLs that point directly to PDFs"""
        print(f"📄 Processing PDF URL: {url}")
        
        try:
            pdf_headers = {
                'Accept': 'application/pdf,application/octet-stream,*/*',
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
            }
            
            response = self.session.get(url, headers=pdf_headers, timeout=30, stream=True)
            
            if response.status_code == 200:
                content_type = response.headers.get('content-type', '')
                print(f"📊 Content-Type: {content_type}")
                
                if 'pdf' in content_type.lower():
                    print("✅ Confirmed PDF download - getting binary content")
                    return self._handle_pdf_content(response.content)
                else:
                    print("⚠️  Expected PDF but got HTML content")
                    if self._is_good_html_content(response.text):
                        return response.text
            
            print(f"❌ PDF download failed with status: {response.status_code}")
            return None
            
        except Exception as e:
            print(f"❌ Error downloading PDF: {e}")
            return None
    
    def _handle_pdf_content(self, pdf_content):
        """Handle PDF content by extracting text"""
        print("📄 Extracting text from PDF content...")
        
        try:
            import pdfplumber
            
            pdf_path = self.scraped_dir / "temp_article.pdf"
            
            # Handle different types of PDF content
            if isinstance(pdf_content, str):
                print("🔄 Converting string PDF to binary...")
                if pdf_content.startswith('%PDF-'):
                    return f"# PDF Content (Text Format)\n\n**Note:** PDF was received as text, not binary.\n\n**Content preview:**\n```\n{pdf_content[:2000]}...\n```"
                pdf_bytes = pdf_content.encode('latin1')
            else:
                pdf_bytes = pdf_content
            
            # Write and extract
            with open(pdf_path, 'wb') as f:
                f.write(pdf_bytes)
            
            with pdfplumber.open(pdf_path) as pdf:
                text_content = []
                print(f"📊 PDF has {len(pdf.pages)} pages")
                
                for i, page in enumerate(pdf.pages):
                    page_text = page.extract_text()
                    if page_text:
                        text_content.append(f"## Page {i+1}\n\n{page_text.strip()}\n")
                
                full_text = "\n".join(text_content)
                pdf_path.unlink()  # Clean up
                
                if full_text.strip():
                    print(f"✅ Extracted {len(full_text)} characters from PDF")
                    return f"# PDF Content\n\n**Extracted from PDF document**\n\n---\n\n{full_text}"
                else:
                    print("❌ No text could be extracted from PDF")
                    return None
                    
        except ImportError:
            print("❌ pdfplumber not installed. Install with: pip install pdfplumber")
            return None
        except Exception as e:
            print(f"❌ Error processing PDF: {e}")
            return None
    
    # ==================== TEXT EXTRACTION & SAVING ====================
    def extract_text_from_html(self, html_content):
        """Extract readable text from HTML"""
        try:
            from bs4 import BeautifulSoup
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Remove script and style elements
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text with structure preserved
            text = soup.get_text(separator='\n', strip=True)
            text = re.sub(r'\n\s*\n', '\n\n', text)
            
            print(f"✅ Extracted {len(text)} characters of text")
            return text
            
        except ImportError:
            print("❌ BeautifulSoup not installed. Please run: pip install beautifulsoup4")
            return None
        except Exception as e:
            print(f"❌ Error extracting text: {e}")
            return None
    
    def save_scraped_content(self, doi, publisher, url, text_content):
        """Save the scraped content to files"""
        self.scraped_dir.mkdir(exist_ok=True)
        
        # Create safe filename
        safe_filename = re.sub(r'[^\w\-_.]', '_', doi)
        
        # Create markdown content
        markdown_content = f"""# Article Content - {doi}

**Publisher:** {publisher}
**Source URL:** {url}
**Scraped on:** {time.strftime('%Y-%m-%d %H:%M:%S')}

---

{text_content}
"""
        
        # Save file
        markdown_path = self.scraped_dir / f"{safe_filename}.md"
        try:
            with open(markdown_path, 'w', encoding='utf-8') as f:
                f.write(markdown_content)
            
            print(f"✅ Content saved to: {markdown_path}")
            return str(markdown_path)
            
        except Exception as e:
            print(f"❌ Error saving content: {e}")
            self.scraped_dir.mkdir(parents=True, exist_ok=True)
            try:
                with open(markdown_path, 'w', encoding='utf-8') as f:
                    f.write(markdown_content)
                print(f"✅ Content saved after creating directory: {markdown_path}")
                return str(markdown_path)
            except:
                return None
    
    def scrape_doi(self, doi):
        """Scrape a DOI and save the content"""
        print(f"\n📥 SCRAPING DOI: {doi}")
        print("-" * 40)
        
        # Get publisher and URL
        publisher = self.identify_publisher(doi)
        url = self.get_publisher_url(doi)
        
        if not url:
            print("❌ Failed to resolve DOI to URL")
            return None
        
        # Scrape page
        html_content = self.scrape_page(url)
        if not html_content:
            print("❌ Failed to scrape page content")
            return None
        
        # Extract text
        text_content = self.extract_text_from_html(html_content)
        if not text_content:
            print("❌ Failed to extract text from HTML")
            return None
        
        # Save content
        saved_path = self.save_scraped_content(doi, publisher, url, text_content)
        if saved_path:
            print(f"✅ Successfully scraped DOI: {doi}")
            print(f"📄 Content saved to: {saved_path}")
            print(f"📊 Total characters: {len(text_content)}")
            
        return saved_path
    
    # ==================== LLM/SUMMARIZER METHODS ====================
    def _find_working_model(self):
        """Test models and return the first one that works"""
        print("🔍 Testing models to find the first working one...")
        
        try:
            from litellm import completion
        except ImportError:
            print("❌ litellm not installed - LLM features will be disabled")
            return None
        
        test_prompt = "Test message. Respond with just 'OK'."
        
        for model in self.models_to_try:
            try:
                print(f"  Testing {model}...", end=" ")
                
                response = completion(
                    model=model,
                    messages=[{"role": "user", "content": test_prompt}],
                    max_tokens=10,
                    temperature=0,
                    api_base=os.getenv('LITELLM_BASE_URL'),
                    api_key=os.getenv('LITELLM_API_KEY')
                )
                
                if response and response.choices and response.choices[0].message.content:
                    print("✅ Working!")
                    print(f"🎉 Selected model: {model}")
                    return model
                    
            except Exception as e:
                print(f"❌ Failed: {str(e)[:50]}...")
                continue
        
        print("😞 No working models found!")
        return None
    
    def call_llm(self, prompt):
        """Make API call using LiteLLM with the working model"""
        if not self.working_model:
            print("❌ No working model available!")
            return None
            
        try:
            from litellm import completion
            
            response = completion(
                model=self.working_model,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=self.max_tokens,
                temperature=0.7,
                api_base=os.getenv('LITELLM_BASE_URL'),
                api_key=os.getenv('LITELLM_API_KEY')
            )
            
            return response.choices[0].message.content
                
        except Exception as e:
            print(f"❌ Error calling LLM API with {self.working_model}: {e}")
            
            # Try to find another working model
            remaining_models = [m for m in self.models_to_try if m != self.working_model]
            if remaining_models:
                old_model = self.working_model
                self.models_to_try = remaining_models
                self.working_model = self._find_working_model()
                
                if self.working_model:
                    print(f"🔄 Switched from {old_model} to {self.working_model}, retrying...")
                    return self.call_llm(prompt)
            
            return None
    
    # ==================== METADATA EXTRACTION METHODS ====================
    def extract_metadata_from_markdown(self, markdown_content):
        """Extract metadata (DOI, Publisher, URL, etc.) from markdown file"""
        metadata = {}
        
        patterns = {
            'doi': r'# Article Content - (10\.\d+/.+?)$',
            'publisher': r'\*\*Publisher:\*\* (.+?)$',
            'source_url': r'\*\*Source URL:\*\* (.+?)$',
            'scraped_date': r'\*\*Scraped on:\*\* (.+?)$'
        }
        
        for key, pattern in patterns.items():
            match = re.search(pattern, markdown_content, re.MULTILINE)
            if match:
                metadata[key] = match.group(1)
        
        return metadata
    
    def extract_article_title(self, markdown_content):
        """Extract the article title from the markdown content"""
        patterns = [
            r'^# (.+?) \| .+?$',
            r'^([^#\n]+?)\n.*?Published:',
            r'# Article Content - .+?\n\n.*?\n\n---\n\n(.+?)(?:\n|$)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, markdown_content, re.MULTILINE | re.DOTALL)
            if match:
                title = match.group(1).strip()
                title = re.sub(r'\s*\|\s*Nature.*$', '', title)
                title = re.sub(r'\s*\|\s*Letters in Mathematical Physics.*$', '', title)
                if len(title) > 10 and not any(word in title.lower() for word in ['skip to', 'menu', 'login']):
                    return title
        
        return "Title not found"
    
    def extract_publication_date(self, markdown_content):
        """Extract publication date from the markdown content"""
        patterns = [
            r'Published:\s*(\d{1,2}\s+\w+\s+\d{4})',
            r'Published on:\s*(\d{1,2}\s+\w+\s+\d{4})',
            r'Published\s+(\d{1,2}\s+\w+\s+\d{4})',
            r'(\d{1,2}\s+\w+\s+\d{4})'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, markdown_content)
            if match:
                return match.group(1)
        
        return "Publication date not found"
    
    def extract_journal_name(self, markdown_content):
        """Extract journal/publication name from the markdown content"""
        patterns = [
            r'# .+? \| (.+?)$',
            r'\*\*Publisher:\*\* (.+?)$',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, markdown_content, re.MULTILINE)
            if match:
                journal = match.group(1).strip()
                if len(journal) > 3 and journal != "Nature":
                    return journal
        
        # Try common journal names
        common_journals = r'Nature Communications|Letters in Mathematical Physics|Science|Nature|Cell|PNAS'
        journal_match = re.search(common_journals, markdown_content)
        if journal_match:
            return journal_match.group(0)
        
        return "Journal not found"
    
    def clean_content_for_llm(self, markdown_content):
        """Clean markdown content by removing navigation, ads, and other noise"""
        lines = markdown_content.split('\n')
        clean_lines = []
        
        in_metadata_section = True
        for line in lines:
            # Skip metadata section
            if line.strip() == '---' and in_metadata_section:
                in_metadata_section = False
                continue
            
            if in_metadata_section:
                continue
                
            # Skip noise patterns
            if any(pattern in line for pattern in SKIP_PATTERNS):
                continue
                
            # Skip very short lines
            if len(line.strip()) < 3:
                clean_lines.append(line)
                continue
                
            clean_lines.append(line)
        
        return '\n'.join(clean_lines)
    
    # ==================== SUMMARIZATION METHODS ====================
    def generate_summary(self, markdown_content):
        """Generate a popular science summary of the article"""
        print("🤖 Generating summary with LLM...")
        
        # Extract metadata
        metadata = self.extract_metadata_from_markdown(markdown_content)
        title = self.extract_article_title(markdown_content)
        pub_date = self.extract_publication_date(markdown_content)
        journal = self.extract_journal_name(markdown_content)
        
        # Clean content
        clean_content = self.clean_content_for_llm(markdown_content)
        
        # Create prompt
        prompt = f"""Du är en vetenskapsjournalist som ska skriva populärvetenskapliga sammanfattningar av forskningsartiklar för allmänheten. 

Analysera följande vetenskapliga artikel och skriv en sammanfattning på cirka 1000 tecken som:

1. Fokuserar på det viktigaste från abstract, introduction, results/conclusions och discussion
2. Är begriplig för personer utan förkunskaper inom forskningsområdet
3. Förklarar varför forskningen är viktig och vad den betyder i praktiken
4. Använder vardagligt språk och undviker teknisk jargong
5. Är engagerande och lättläst

Efter sammanfattningen, ge 3-4 förslag på engagerande rubriker som skulle passa för en publikation. Rubrikerna ska vara:
- Begripliga för allmänheten
- Fånga intresse och nyfikenhet
- Korta och slagkraftiga (max 8-10 ord)
- Undvika teknisk jargong

ARTIKEL ATT SAMMANFATTA:
{clean_content[:8000]}  
"""

        # Call LLM
        summary = self.call_llm(prompt)
        
        if summary:
            return {
                'title': title,
                'journal': journal,
                'publication_date': pub_date,
                'doi': metadata.get('doi', 'Not found'),
                'source_url': metadata.get('source_url', ''),
                'summary': summary.strip(),
                'generated_date': datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            }
        else:
            return None
    
    def format_summary_document(self, summary_data):
        """Format the summary into a readable document"""
        doi_link = f"https://doi.org/{summary_data['doi']}" if summary_data['doi'] != 'Not found' else summary_data.get('source_url', '')
        
        document = f"""# {summary_data['title']}

**Publikation:** {summary_data['journal']}
**Publicerad:** {summary_data['publication_date']}
**DOI:** {summary_data['doi']}

## Populärvetenskaplig sammanfattning

{summary_data['summary']}

---

**Läs hela artikeln:** [{summary_data['doi']}]({doi_link})

*Sammanfattning genererad: {summary_data['generated_date']}*
"""
        return document
    
    def save_summary(self, summary_data):
        """Save summary to both markdown and PDF files"""
        self.summaries_dir.mkdir(exist_ok=True)
        
        # Create safe filename
        safe_filename = re.sub(r'[^\w\-_.]', '_', summary_data['doi'])
        
        # Format and save markdown
        document = self.format_summary_document(summary_data)
        md_path = self.summaries_dir / f"{safe_filename}_summary.md"
        
        try:
            with open(md_path, 'w', encoding='utf-8') as f:
                f.write(document)
            print(f"✅ Summary saved to: {md_path}")
        except Exception as e:
            print(f"❌ Error saving summary: {e}")
            self.summaries_dir.mkdir(parents=True, exist_ok=True)
            try:
                with open(md_path, 'w', encoding='utf-8') as f:
                    f.write(document)
                print(f"✅ Summary saved after creating directory: {md_path}")
            except:
                return None
        
        # Save as PDF
        pdf_path = self._save_summary_pdf(summary_data, safe_filename)
        if pdf_path:
            print(f"✅ PDF summary saved to: {pdf_path}")
        
        return str(md_path)
    
    def _save_summary_pdf(self, summary_data, safe_filename):
        """Save individual summary as PDF"""
        try:
            from reportlab.lib import colors
            from reportlab.lib.pagesizes import letter, A4
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, KeepTogether
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import inch
            from reportlab.platypus.flowables import HRFlowable
            
            self.summaries_dir.mkdir(exist_ok=True)
            
            pdf_path = self.summaries_dir / f"{safe_filename}_summary.pdf"
            
            # Create PDF
            doc = SimpleDocTemplate(str(pdf_path), pagesize=A4, 
                                  rightMargin=72, leftMargin=72, 
                                  topMargin=72, bottomMargin=72)
            styles = getSampleStyleSheet()
            story = []
            
            # Custom styles
            title_style = ParagraphStyle(
                'CustomTitle',
                parent=styles['Heading1'],
                fontSize=20,
                spaceAfter=20,
                textColor=colors.darkblue,
                alignment=0
            )
            
            subtitle_style = ParagraphStyle(
                'CustomSubtitle',
                parent=styles['Heading2'],
                fontSize=14,
                spaceAfter=15,
                textColor=colors.darkgreen
            )
            
            meta_style = ParagraphStyle(
                'MetaStyle',
                parent=styles['Normal'],
                fontSize=10,
                textColor=colors.grey,
                spaceAfter=8
            )
            
            summary_style = ParagraphStyle(
                'SummaryStyle',
                parent=styles['Normal'],
                fontSize=12,
                leading=16,
                spaceAfter=12,
                alignment=4
            )
            
            headline_style = ParagraphStyle(
                'HeadlineStyle',
                parent=styles['Normal'],
                fontSize=11,
                leftIndent=20,
                spaceAfter=6
            )
            
            # Build PDF content
            story.append(Paragraph(summary_data['title'], title_style))
            story.append(Spacer(1, 10))
            
            story.append(Paragraph(f"<b>Publikation:</b> {summary_data['journal']}", meta_style))
            story.append(Paragraph(f"<b>Publicerad:</b> {summary_data['publication_date']}", meta_style))
            story.append(Paragraph(f"<b>DOI:</b> {summary_data['doi']}", meta_style))
            story.append(Spacer(1, 15))
            
            story.append(HRFlowable(width="100%", thickness=1, lineCap='round', color=colors.lightgrey))
            story.append(Spacer(1, 15))
            
            story.append(Paragraph("Populärvetenskaplig sammanfattning", subtitle_style))
            
            # Parse summary and headlines
            summary_text = summary_data['summary']
            headlines = []
            
            if "RUBRIKFÖRSLAG:" in summary_text:
                parts = summary_text.split("RUBRIKFÖRSLAG:")
                main_summary = parts[0].strip()
                headlines_text = parts[1].strip()
                
                for line in headlines_text.split('\n'):
                    line = line.strip()
                    if line and (line.startswith(('1.', '2.', '3.', '4.')) or line.startswith('-')):
                        headline = re.sub(r'^\d+\.\s*', '', line)
                        headline = re.sub(r'^-\s*', '', headline)
                        headline = headline.strip('[]')
                        if headline:
                            headlines.append(headline)
            else:
                main_summary = summary_text
            
            story.append(Paragraph(main_summary, summary_style))
            
            if headlines:
                story.append(Spacer(1, 15))
                story.append(Paragraph("Förslag på rubriker för publicering", subtitle_style))
                for i, headline in enumerate(headlines, 1):
                    story.append(Paragraph(f"{i}. {headline}", headline_style))
            
            story.append(Spacer(1, 20))
            story.append(HRFlowable(width="100%", thickness=1, lineCap='round', color=colors.lightgrey))
            story.append(Spacer(1, 10))
            
            doi_link = f"https://doi.org/{summary_data['doi']}" if summary_data['doi'] != 'Not found' else summary_data.get('source_url', '')
            if doi_link:
                story.append(Paragraph(f'<b>Läs hela artikeln:</b> <link href="{doi_link}" color="blue">{summary_data["doi"]}</link>', meta_style))
            
            story.append(Spacer(1, 5))
            story.append(Paragraph(f"<i>Sammanfattning genererad: {summary_data['generated_date']}</i>", meta_style))
            
            doc.build(story)
            return str(pdf_path)
            
        except ImportError:
            print("⚠️  ReportLab not installed - skipping individual PDF generation")
            return None
        except Exception as e:
            print(f"❌ Error generating summary PDF: {e}")
            return None
    
    def summarize_article(self, markdown_file_path):
        """Generate summary from a scraped markdown file"""
        print(f"\n🤖 SUMMARIZING: {Path(markdown_file_path).name}")
        print("-" * 40)
        
        try:
            with open(markdown_file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            summary_data = self.generate_summary(content)
            
            if summary_data:
                output_path = self.save_summary(summary_data)
                print(f"✅ Successfully summarized: {summary_data['title'][:50]}...")
                return output_path
            else:
                print("❌ Failed to generate summary")
                return None
                
        except Exception as e:
            print(f"❌ Error summarizing {markdown_file_path}: {e}")
            return None
    
    # ==================== NEWS EVALUATION METHODS ====================
    def evaluate_news_value(self, summary_data_list):
        """Evaluate news value of all processed articles and create a ranked report"""
        if not summary_data_list:
            print("❌ No articles to evaluate")
            return None
            
        if not self.working_model:
            print("❌ No working LLM model for news evaluation")
            return None
            
        print(f"\n📊 EVALUATING NEWS VALUE FOR {len(summary_data_list)} ARTICLES")
        print("=" * 60)
        
        evaluations = []
        
        for i, summary_data in enumerate(summary_data_list):
            print(f"🔍 Evaluating article {i+1}/{len(summary_data_list)}: {summary_data['title'][:50]}...")
            
            # Create evaluation prompt
            evaluation_prompt = f"""Du är en erfaren nyhetschef som ska bedöma nyhetsværdigheten av vetenskapliga artiklar för kommunikationsavdelningen på ett universitet.

Bedöm följande forskningsartikel enligt dessa parametrar (skala 1-10):

1. **Samhällsrelevans (1-10)**: Påverkar resultaten vardagslivet? Direkta praktiska tillämpningar? Relaterar till aktuella samhällsproblem?
2. **Vetenskaplig genomslagskraft (1-10)**: Publicerad i högrankad tidskrift? Genombrott inom området? Kan förändra etablerad kunskap?
3. **Medialt intresse (1-10)**: Lätt att förklara för allmänheten? Visuellt/emotionellt engagerande? Koppling till populärkultur/trender?
4. **Aktualitet/Timing (1-10)**: Koppling till pågående debatter? Säsongsbunden relevans? Aktuella händelser?
5. **Överraskningsfaktor (1-10)**: Oväntat resultat? Utmanar förutfattade meningar? "Wow-faktor"?
6. **Målgruppsbredd (1-10)**: Intressant för bred allmänhet? Flera demografiska grupper? International appeal?

ARTIKEL ATT BEDÖMA:
**Titel:** {summary_data['title']}
**Tidskrift:** {summary_data['journal']}
**Sammanfattning:** {summary_data['summary']}

Svara i exakt detta format:
SAMHÄLLSRELEVANS: [poäng] - [kort motivering]
VETENSKAPLIG_GENOMSLAGSKRAFT: [poäng] - [kort motivering]
MEDIALT_INTRESSE: [poäng] - [kort motivering]
AKTUALITET: [poäng] - [kort motivering]
ÖVERRASKNINGSFAKTOR: [poäng] - [kort motivering]
MÅLGRUPPSBREDD: [poäng] - [kort motivering]
TOTALT: [summa av alla poäng]
REKOMMENDATION: [Hög prioritet/Medel prioritet/Låg prioritet] - [kort förklaring]"""

            evaluation_response = self.call_llm(evaluation_prompt)
            
            if evaluation_response:
                evaluation = self._parse_evaluation_response(evaluation_response, summary_data)
                evaluations.append(evaluation)
                print(f"✅ Evaluated: Total score {evaluation['total_score']}/60")
            else:
                print(f"❌ Failed to evaluate article")
                default_evaluation = {
                    'title': summary_data['title'],
                    'doi': summary_data['doi'],
                    'journal': summary_data['journal'],
                    'summary': summary_data['summary'],
                    'samhallsrelevans': {'score': 0, 'motivation': 'Evaluation failed'},
                    'vetenskaplig_genomslagskraft': {'score': 0, 'motivation': 'Evaluation failed'},
                    'medialt_intresse': {'score': 0, 'motivation': 'Evaluation failed'},
                    'aktualitet': {'score': 0, 'motivation': 'Evaluation failed'},
                    'overraskningsfaktor': {'score': 0, 'motivation': 'Evaluation failed'},
                    'malgruppsbredd': {'score': 0, 'motivation': 'Evaluation failed'},
                    'total_score': 0,
                    'recommendation': 'Evaluation failed',
                    'raw_response': 'Failed to get evaluation'
                }
                evaluations.append(default_evaluation)
            
            time.sleep(1)
        
        if not evaluations or all(e['total_score'] == 0 for e in evaluations):
            print("❌ All evaluations failed - LLM service may be down")
            return None
        
        # Sort by score
        evaluations.sort(key=lambda x: x['total_score'], reverse=True)
        
        # Save report
        try:
            report_paths = self._save_news_evaluation_report(evaluations)
            
            print(f"\n🎉 NEWS EVALUATION COMPLETE")
            if report_paths:
                print(f"📊 Report saved: {report_paths}")
            
            print(f"\n🏆 TOP 3 RECOMMENDATIONS:")
            for i, eval_data in enumerate(evaluations[:3]):
                print(f"  {i+1}. {eval_data['title'][:60]}... (Score: {eval_data['total_score']}/60)")
            
            return report_paths
            
        except Exception as e:
            print(f"❌ Error saving evaluation reports: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def _parse_evaluation_response(self, response, summary_data):
        """Parse the LLM evaluation response into structured data"""
        evaluation = {
            'title': summary_data['title'],
            'doi': summary_data['doi'],
            'journal': summary_data['journal'],
            'summary': summary_data['summary'],
            'samhallsrelevans': {'score': 0, 'motivation': ''},
            'vetenskaplig_genomslagskraft': {'score': 0, 'motivation': ''},
            'medialt_intresse': {'score': 0, 'motivation': ''},
            'aktualitet': {'score': 0, 'motivation': ''},
            'overraskningsfaktor': {'score': 0, 'motivation': ''},
            'malgruppsbredd': {'score': 0, 'motivation': ''},
            'total_score': 0,
            'recommendation': '',
            'raw_response': response
        }
        
        try:
            lines = response.strip().split('\n')
            
            for line in lines:
                line = line.strip()
                
                # Parse each score line
                score_patterns = {
                    'SAMHÄLLSRELEVANS:': 'samhallsrelevans',
                    'VETENSKAPLIG_GENOMSLAGSKRAFT:': 'vetenskaplig_genomslagskraft',
                    'MEDIALT_INTRESSE:': 'medialt_intresse',
                    'AKTUALITET:': 'aktualitet',
                    'ÖVERRASKNINGSFAKTOR:': 'overraskningsfaktor',
                    'MÅLGRUPPSBREDD:': 'malgruppsbredd'
                }
                
                for pattern, key in score_patterns.items():
                    if line.startswith(pattern):
                        parts = line.replace(pattern, '').strip()
                        parts = parts.replace('–', '-').split(' - ', 1)
                        evaluation[key]['score'] = int(parts[0].strip())
                        evaluation[key]['motivation'] = parts[1].strip() if len(parts) > 1 else ''
                        break
                
                if line.startswith('TOTALT:'):
                    total_str = line.replace('TOTALT:', '').strip()
                    evaluation['total_score'] = int(total_str.split()[0])
                
                elif line.startswith('REKOMMENDATION:'):
                    evaluation['recommendation'] = line.replace('REKOMMENDATION:', '').strip()
            
            # Calculate total if needed
            calculated_total = sum(evaluation[key]['score'] for key in score_patterns.values())
            if evaluation['total_score'] != calculated_total:
                evaluation['total_score'] = calculated_total
        
        except Exception as e:
            print(f"⚠️  Error parsing evaluation: {e}")
        
        return evaluation
    
    def _save_news_evaluation_report(self, evaluations):
        """Save the news evaluation report as markdown"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = Path(f"news_evaluation_report_{timestamp}.md")
        
        # Create markdown report
        report_content = f"""# Nyhetsbedömning - Forskningsartiklar
**Genererad:** {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
**Antal artiklar:** {len(evaluations)}

## 📊 Sammanfattning
Artiklar rangordnade efter total nyhetsvärdering (max 60 poäng):

"""
        
        # Summary table
        for i, eval_data in enumerate(evaluations):
            priority_emoji = "🔴" if "Hög prioritet" in eval_data['recommendation'] else "🟡" if "Medel prioritet" in eval_data['recommendation'] else "🟢"
            report_content += f"{i+1}. **{eval_data['title']}** - {eval_data['total_score']}/60 {priority_emoji}\n"
        
        report_content += f"\n---\n\n## 🏆 Detaljerad bedömning\n\n"
        
        # Detailed evaluations
        for i, eval_data in enumerate(evaluations):
            priority_emoji = "🔴" if "Hög prioritet" in eval_data['recommendation'] else "🟡" if "Medel prioritet" in eval_data['recommendation'] else "🟢"
            
            report_content += f"""### {i+1}. {eval_data['title']} {priority_emoji}

**DOI:** {eval_data['doi']}  
**Tidskrift:** {eval_data['journal']}  
**Total poäng:** {eval_data['total_score']}/60

#### Sammanfattning
{eval_data['summary']}

#### Bedömning per parameter
| Parameter | Poäng | Motivering |
|-----------|-------|------------|
| **Samhällsrelevans** | {eval_data['samhallsrelevans']['score']}/10 | {eval_data['samhallsrelevans']['motivation']} |
| **Vetenskaplig genomslagskraft** | {eval_data['vetenskaplig_genomslagskraft']['score']}/10 | {eval_data['vetenskaplig_genomslagskraft']['motivation']} |
| **Medialt intresse** | {eval_data['medialt_intresse']['score']}/10 | {eval_data['medialt_intresse']['motivation']} |
| **Aktualitet/Timing** | {eval_data['aktualitet']['score']}/10 | {eval_data['aktualitet']['motivation']} |
| **Överraskningsfaktor** | {eval_data['overraskningsfaktor']['score']}/10 | {eval_data['overraskningsfaktor']['motivation']} |
| **Målgruppsbredd** | {eval_data['malgruppsbredd']['score']}/10 | {eval_data['malgruppsbredd']['motivation']} |

**Rekommendation:** {eval_data['recommendation']}

---

"""
        
        # Methodology section
        report_content += f"""## 📋 Bedömningsmetodik

Varje artikel bedöms enligt 6 parametrar på en skala 1-10:

1. **Samhällsrelevans**: Påverkar resultaten vardagslivet för vanliga människor? Har forskningen direkta praktiska tillämpningar?
2. **Vetenskaplig genomslagskraft**: Publicerad i högrankad tidskrift? Genombrott inom forskningsområdet? Kan förändra etablerad kunskap?
3. **Medialt intresse**: Lätt att förklara för allmänheten? Visuellt/emotionellt engagerande? Koppling till populärkultur/trender?
4. **Aktualitet/Timing**: Koppling till pågående debatter? Säsongsbunden relevans? Aktuella händelser i världen?
5. **Överraskningsfaktor**: Oväntat resultat? Utmanar förutfattade meningar? "Wow-faktor"?
6. **Målgruppsbredd**: Intressant för bred allmänhet? Flera demografiska grupper? International appeal?

**Maximal totalpoäng:** 60  
**Rekommendationer:**
- 🔴 **Hög prioritet:** 40+ poäng
- 🟡 **Medel prioritet:** 25-39 poäng  
- 🟢 **Låg prioritet:** <25 poäng

*Rapport genererad av Integrated Article Processor v3.0*
"""
        
        # Save report
        try:
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write(report_content)
            
            print(f"✅ News evaluation report saved to: {report_path}")
            return str(report_path)
            
        except Exception as e:
            print(f"❌ Error saving news evaluation report: {e}")
            return None
    
    # ==================== PROCESSING METHODS ====================
    def process_doi(self, doi):
        """Complete workflow: scrape DOI -> generate summary"""
        print(f"🚀 PROCESSING DOI: {doi}")
        print("=" * 60)
        
        results = {
            'doi': doi,
            'scraped_path': None,
            'summary_path': None,
            'summary_data': None,
            'success': False
        }
        
        # STEP 1: SCRAPING
        scraped_path = self.scrape_doi(doi)
        
        if not scraped_path:
            print("❌ SCRAPING FAILED - Cannot proceed to summarization")
            return results
        
        results['scraped_path'] = scraped_path
        print(f"✅ SCRAPING SUCCESSFUL")
        
        # STEP 2: SUMMARIZING
        if not self.working_model:
            print("⚠️  Skipping summarization - no working LLM model")
            results['success'] = True
            return results
        
        summary_path = self.summarize_article(scraped_path)
        
        if summary_path:
            results['summary_path'] = summary_path
            
            # Get summary data
            try:
                with open(scraped_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                summary_data = self.generate_summary(content)
                results['summary_data'] = summary_data
            except Exception as e:
                print(f"⚠️  Could not extract summary data: {e}")
            
            print(f"✅ SUMMARIZATION SUCCESSFUL")
            results['success'] = True
        else:
            print("❌ SUMMARIZATION FAILED")
            results['success'] = True  # Still success since scraping worked
        
        # FINAL REPORT
        print(f"\n🎉 PROCESSING COMPLETE FOR DOI: {doi}")
        print("=" * 60)
        print(f"📄 Scraped file: {Path(results['scraped_path']).name}")
        if results['summary_path']:
            print(f"📋 Summary file: {Path(results['summary_path']).name}")
            if results['summary_data']:
                print(f"📰 Title: {results['summary_data']['title'][:60]}...")
                print(f"🔬 Journal: {results['summary_data']['journal']}")
        else:
            print("📋 Summary: Not generated")
        
        return results
    
    def process_multiple_dois(self, dois):
        """Process multiple DOIs in sequence with delays between each"""
        print(f"🚀 PROCESSING {len(dois)} DOIs SEQUENTIALLY")
        print("=" * 60)
        print("⏱️  Processing one DOI at a time with delays to avoid rate limiting")
        print()
        
        results = []
        successful = 0
        failed = 0
        
        for i, doi in enumerate(dois):
            print(f"\n{'='*20} DOI {i+1}/{len(dois)} {'='*20}")
            print(f"📄 Current DOI: {doi}")
            
            result = self.process_doi(doi)
            results.append(result)
            
            if result['success']:
                successful += 1
                print(f"✅ SUCCESS - DOI {i+1} processed successfully")
            else:
                failed += 1
                print(f"❌ FAILED - DOI {i+1} processing failed")
            
            print(f"📊 Progress: {successful} successful, {failed} failed out of {i+1} processed")
            
            # Delay between DOIs
            if i < len(dois) - 1:
                print(f"\n⏳ Waiting {SCRAPING_DELAY} seconds before next DOI...")
                print("   (This delay helps avoid rate limiting from publishers)")
                
                for remaining in range(SCRAPING_DELAY, 0, -1):
                    print(f"   ⏰ {remaining} seconds remaining...", end='\r')
                    time.sleep(1)
                print("   ✅ Ready for next DOI!                    ")
        
        # Final summary
        print(f"\n🏁 BATCH PROCESSING COMPLETE")
        print("=" * 60)
        print(f"✅ Successful: {successful}")
        print(f"❌ Failed: {failed}")
        print(f"📊 Success rate: {successful/len(dois)*100:.1f}%")
        
        # List generated files
        print(f"\n📁 Generated files:")
        for result in results:
            if result['success']:
                print(f"  📄 {result['doi']}")
                print(f"    └─ Scraped: {Path(result['scraped_path']).name}")
                if result['summary_path']:
                    print(f"    └─ Summary: {Path(result['summary_path']).name}")
        
        # NEWS EVALUATION
        summary_data_list = []
        for result in results:
            if result['success'] and result.get('summary_data') and result.get('summary_path'):
                summary_data_list.append(result['summary_data'])
        
        if summary_data_list and len(summary_data_list) > 1:
            print(f"\n🎯 STARTING NEWS EVALUATION FOR {len(summary_data_list)} SUMMARIZED ARTICLES")
            print("📊 All articles have been scraped and summarized - now evaluating news value...")
            evaluation_report = self.evaluate_news_value(summary_data_list)
            if evaluation_report:
                print(f"✅ News evaluation complete!")
                print(f"   📄 Report: {evaluation_report}")
            else:
                print("❌ News evaluation failed - LLM may be unavailable")
        elif len(summary_data_list) == 1:
            print(f"\n⚠️  Only 1 article was successfully summarized - skipping news evaluation")
        else:
            print(f"\n⚠️  No articles were summarized successfully - skipping news evaluation")
        
        return results
    
    # ==================== EXCEL PROCESSING METHODS ====================
    def extract_dois_from_excel(self, excel_path):
        """Extract DOIs from Excel file (Scopus export format)"""
        print(f"📊 EXTRACTING DOIs FROM EXCEL FILE")
        print("-" * 40)
        print(f"📁 File: {excel_path}")
        
        try:
            import pandas as pd
            
            df = pd.read_excel(excel_path)
            print(f"📋 Loaded Excel with {len(df)} rows and {len(df.columns)} columns")
            print(f"🔍 Available columns: {list(df.columns)}")
            
            # Find DOI column
            doi_column = None
            
            # Try multiple strategies
            for col in df.columns:
                if str(col).strip().lower() == 'doi':
                    doi_column = col
                    print(f"✅ Found exact DOI column: '{col}'")
                    break
            
            if not doi_column:
                for col in df.columns:
                    if 'doi' in str(col).lower():
                        doi_column = col
                        print(f"✅ Found DOI-containing column: '{col}'")
                        break
            
            if not doi_column:
                print("🔍 No DOI column name found, checking content...")
                for col in df.columns:
                    sample_values = df[col].dropna().head(3).astype(str)
                    if any(val.startswith('10.') for val in sample_values):
                        doi_column = col
                        print(f"✅ Found column with DOI-like content: '{col}'")
                        break
            
            if not doi_column:
                print("❌ Could not automatically detect DOI column!")
                return []
            
            # Extract and clean DOIs
            dois = []
            invalid_count = 0
            
            print(f"\n📝 Processing DOIs from column '{doi_column}'...")
            
            for idx, row in df.iterrows():
                doi = row[doi_column]
                
                if pd.isna(doi) or not doi:
                    invalid_count += 1
                    continue
                
                doi_str = str(doi).strip()
                
                if not doi_str.startswith('10.'):
                    print(f"⚠️  Row {idx+1}: Invalid DOI format: '{doi_str}'")
                    invalid_count += 1
                    continue
                
                # Clean URLs if present
                if 'doi.org/' in doi_str:
                    doi_str = doi_str.split('doi.org/')[-1]
                
                dois.append(doi_str)
            
            print(f"✅ Extracted {len(dois)} valid DOIs")
            if invalid_count > 0:
                print(f"⚠️  Skipped {invalid_count} invalid/empty DOIs")
            
            # Show preview
            if dois:
                print(f"📝 First few DOIs:")
                for i, doi in enumerate(dois[:5]):
                    print(f"   {i+1}. {doi}")
                if len(dois) > 5:
                    print(f"   ... and {len(dois)-5} more")
            
            return dois
            
        except Exception as e:
            print(f"❌ Error reading Excel file: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def process_excel_file(self, excel_path):
        """Process entire Excel file: extract DOIs -> scrape all -> summarize all"""
        print(f"🚀 PROCESSING EXCEL FILE: {Path(excel_path).name}")
        print("=" * 60)
        
        # Extract DOIs
        dois = self.extract_dois_from_excel(excel_path)
        
        if not dois:
            print("❌ No valid DOIs found in Excel file")
            return []
        
        # Confirm processing
        print(f"\n🎯 Ready to process {len(dois)} DOIs")
        print(f"⏱️  Estimated time: ~{len(dois) * (SCRAPING_DELAY + 1)} seconds")
        print(f"📋 Processing will include {SCRAPING_DELAY}-second delays between DOIs")
        confirm = input("Continue? (y/n): ").strip().lower()
        
        if confirm != 'y':
            print("👋 Processing cancelled")
            return []
        
        # Process all DOIs
        print(f"\n🚀 Starting batch processing...")
        results = self.process_multiple_dois(dois)
        
        # Generate report
        self._generate_excel_report(results, excel_path)
        
        return results
    
    def _generate_excel_report(self, results, original_excel_path):
        """Generate a summary report of the processing results"""
        print(f"\n📊 GENERATING PROCESSING REPORT")
        print("-" * 35)
        
        try:
            import pandas as pd
            
            # Create report data
            report_data = []
            
            for result in results:
                summary_data = result.get('summary_data', {})
                
                report_row = {
                    'DOI': result['doi'],
                    'Status': 'Success' if result['success'] else 'Failed',
                    'Scraped': 'Yes' if result['scraped_path'] else 'No',
                    'Summarized': 'Yes' if result['summary_path'] else 'No',
                    'Title': summary_data.get('title', 'N/A'),
                    'Journal': summary_data.get('journal', 'N/A'),
                    'Publication_Date': summary_data.get('publication_date', 'N/A'),
                    'Scraped_File': Path(result['scraped_path']).name if result['scraped_path'] else 'N/A',
                    'Summary_File': Path(result['summary_path']).name if result['summary_path'] else 'N/A'
                }
                report_data.append(report_row)
            
            # Create and save report
            report_df = pd.DataFrame(report_data)
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            original_name = Path(original_excel_path).stem
            report_path = f"processing_report_{original_name}_{timestamp}.xlsx"
            
            report_df.to_excel(report_path, index=False)
            
            print(f"✅ Processing report saved: {report_path}")
            
            # Print statistics
            total = len(results)
            successful = sum(1 for r in results if r['success'])
            scraped = sum(1 for r in results if r['scraped_path'])
            summarized = sum(1 for r in results if r['summary_path'])
            
            print(f"📈 SUMMARY STATISTICS:")
            print(f"   Total DOIs: {total}")
            print(f"   Successful: {successful} ({successful/total*100:.1f}%)")
            print(f"   Scraped: {scraped} ({scraped/total*100:.1f}%)")
            print(f"   Summarized: {summarized} ({summarized/total*100:.1f}%)")
            
            return report_path
            
        except Exception as e:
            print(f"❌ Error generating report: {e}")
            return None
    
    # ==================== UTILITY METHODS ====================
    def get_status(self):
        """Get status of the processor components"""
        print("🔧 SYSTEM STATUS")
        print("-" * 20)
        print(f"📥 DOI Scraper: Ready")
        print(f"🤖 LLM Model: {self.working_model or 'Not available'}")
        print(f"📁 Scraped files dir: {self.scraped_dir}")
        print(f"📁 Summaries dir: {self.summaries_dir}")
        
        # Count existing files
        scraped_count = len(list(self.scraped_dir.glob("*.md")))
        summary_count = len(list(self.summaries_dir.glob("*.md")))
        
        print(f"📊 Existing scraped files: {scraped_count}")
        print(f"📊 Existing summaries: {summary_count}")

# ==================== MAIN FUNCTION ====================
def main():
    """Interactive main function"""
    print("🔬 Integrated Article Processor v3.0")
    print("=" * 40)
    print("All-in-one DOI scraper + LLM summarizer")
    
    # Check environment
    if not Path('.env').exists():
        print("\n⚠️  Warning: .env file not found!")
        print("Create a .env file with:")
        print("LITELLM_BASE_URL=your-base-url")
        print("LITELLM_API_KEY=your-api-key")
        print("(Scraping will still work without LLM configuration)")
        
        proceed = input("\nProceed anyway? (y/n): ").strip().lower()
        if proceed != 'y':
            return
    
    # Initialize processor
    processor = IntegratedArticleProcessor()
    
    # Show status
    processor.get_status()
    
    # Main menu
    print(f"\n📝 CHOOSE PROCESSING MODE")
    print("-" * 25)
    print("1. Single DOI")
    print("2. Multiple DOIs (comma-separated)")
    print("3. Excel file (Scopus export)")
    print("4. Quit")
    
    choice = input("\nEnter choice (1-4): ").strip()
    
    if choice == '1':
        # Single DOI
        doi = input("\nEnter DOI: ").strip()
        if not doi:
            print("❌ No DOI provided")
            return
        
        print(f"\n🎯 Processing single DOI...")
        result = processor.process_doi(doi)
        results = [result]
        
    elif choice == '2':
        # Multiple DOIs
        user_input = input("\nEnter DOIs (comma-separated): ").strip()
        if not user_input:
            print("❌ No DOIs provided")
            return
        
        dois = [doi.strip() for doi in user_input.split(',') if doi.strip()]
        print(f"\n🎯 Processing {len(dois)} DOIs...")
        results = processor.process_multiple_dois(dois)
        
    elif choice == '3':
        # Excel file
        excel_path = input("\nEnter path to Excel file: ").strip()
        
        # Check if file exists
        if not Path(excel_path).exists():
            current_dir_path = Path.cwd() / excel_path
            if current_dir_path.exists():
                excel_path = str(current_dir_path)
            else:
                print(f"❌ File not found: {excel_path}")
                print("Available Excel files in current directory:")
                excel_files = list(Path.cwd().glob("*.xlsx")) + list(Path.cwd().glob("*.xls"))
                if excel_files:
                    for f in excel_files:
                        print(f"   📄 {f.name}")
                else:
                    print("   (No Excel files found)")
                return
        
        print(f"\n🎯 Processing Excel file...")
        results = processor.process_excel_file(excel_path)
        
    elif choice == '4':
        print("👋 Goodbye!")
        return
        
    else:
        print("❌ Invalid choice")
        return
    
    # Final message
    if results:
        successful_results = [r for r in results if r['success']]
        if successful_results:
            print(f"\n✅ Processing complete! Check these folders:")
            print(f"   📁 scraped_html/ - for raw article content")
            print(f"   📁 summaries/ - for markdown summaries")
            print(f"   📄 summaries/*_summary.pdf - for individual PDF summaries")
            print(f"   📄 news_evaluation_report_*.md - for evaluation report")
            if choice == '3':
                print(f"   📊 processing_report_*.xlsx - for detailed processing results")
        else:
            print(f"\n❌ No DOIs were successfully processed.")
    else:
        print(f"\n❌ No results to show.")

if __name__ == "__main__":
    main()