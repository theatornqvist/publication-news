import requests
import time
import re
import os
from urllib.parse import urlparse
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Lazy imports - these will be imported only when needed
# This avoids import conflicts at startup

class IntegratedArticleProcessor:
    def __init__(self, models_to_try=None):
        """
        Initialize the integrated processor with both scraping and summarizing capabilities
        """
        print("🚀 Initializing Integrated Article Processor")
        print("=" * 50)
        
        # Load environment variables
        load_dotenv()
        
        # ==================== SCRAPER SETUP ====================
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        })
        
        # Create output directories
        self.scraped_dir = Path("scraped_html")
        self.scraped_dir.mkdir(exist_ok=True)
        
        self.summaries_dir = Path("summaries")
        self.summaries_dir.mkdir(exist_ok=True)
        
        # ==================== SUMMARIZER SETUP ====================
        # Models to try on LiteLLM proxy
        self.models_to_try = models_to_try or [
            "claude-haiku-3.5",
            "claude-sonnet-3.7", 
            "gpt-4.1-2025-04-14",
            "gpt-4.5-preview",
            "claude-sonnet-4",
            "o1"
        ]
        
        self.working_model = None
        self.max_tokens = 2000
        
        # Set LiteLLM configuration from environment variables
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
        
        print("✅ Initialization complete!\n")
    
    # ==================== SCRAPER METHODS ====================
    
    def identify_publisher(self, doi):
        """Identify publisher from DOI"""
        print(f"🔍 Identifying publisher for DOI: {doi}")
        
        # Common publisher prefixes
        publishers = {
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
        
        for prefix, publisher in publishers.items():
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
            
            elif response.status_code == 403:
                print("⚠️  DOI resolver blocked (403) - trying direct URL construction...")
                return self._construct_direct_url(doi)
            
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
        
        # Extract publisher prefix and suffix
        if '/' not in doi:
            print("❌ Invalid DOI format")
            return None
        
        prefix, suffix = doi.split('/', 1)
        
        # Direct URL patterns for major publishers
        url_patterns = {
            '10.1038': f"https://www.nature.com/articles/{suffix}",
            '10.1016': f"https://www.sciencedirect.com/science/article/pii/{suffix.replace('.', '').replace('/', '')}",
            '10.1109': f"https://ieeexplore.ieee.org/document/{suffix.split('.')[-1]}/",
            '10.1007': f"https://link.springer.com/article/{doi}",
            '10.1371': f"https://journals.plos.org/plosone/article?id={doi}",
            '10.3390': f"https://www.mdpi.com/{suffix}",
            '10.1080': f"https://www.tandfonline.com/doi/full/{doi}",
            '10.1002': f"https://onlinelibrary.wiley.com/doi/{doi}",
            '10.1093': f"https://academic.oup.com/search-results?q={doi}",
            '10.1177': f"https://journals.sagepub.com/doi/{doi}",
            '10.3389': f"https://www.frontiersin.org/articles/{doi}/full",
            '10.1145': f"https://dl.acm.org/doi/{doi}"
        }
        
        # Try to find matching pattern
        for pattern_prefix, url_template in url_patterns.items():
            if prefix == pattern_prefix:
                constructed_url = url_template
                print(f"✅ Constructed URL: {constructed_url}")
                return constructed_url
        
        # Fallback - try generic patterns
        generic_patterns = [
            f"https://doi.org/{doi}",  # Still try DOI but won't work if blocked
            f"https://www.{prefix.replace('.', '')}.com/article/{suffix}",
        ]
        
        print(f"⚠️  No specific pattern for {prefix}, trying generic approach")
        return generic_patterns[1]  # Skip DOI resolver since it's blocked
    
    def scrape_page(self, url):
        """Scrape the HTML content from the publisher page with better bot detection avoidance"""
        print(f"📄 Scraping content from: {url}")
        
        # Check if URL points directly to a PDF
        if url.lower().endswith('.pdf'):
            print("📄 URL points to PDF - switching to PDF processing...")
            return self._handle_pdf_url(url)
        
        # Check if this might redirect to PDF (common patterns)
        pdf_indicators = ['/pdf/', 'filetype=pdf', 'download=pdf', '.pdf?']
        if any(indicator in url.lower() for indicator in pdf_indicators):
            print("📄 URL likely points to PDF - checking content type...")
            # Try to get content-type header first
            try:
                head_response = self.session.head(url, timeout=10)
                content_type = head_response.headers.get('content-type', '')
                if 'pdf' in content_type.lower():
                    print("📄 Confirmed PDF content - switching to PDF processing...")
                    return self._handle_pdf_url(url)
            except:
                pass  # Continue with normal processing if head request fails
        
        # Try multiple HTML scraping strategies
        # For IEEE: Skip requests strategy, go straight to Selenium
        if 'ieee' in url.lower():
            print("🎯 IEEE detected - skipping requests, using Selenium directly")
            strategies = [self._scrape_with_selenium_fallback]
        else:
            strategies = [
                self._scrape_with_session_cookies,
                self._scrape_with_selenium_fallback
            ]
        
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
                
                # Special handling for PDF content that was already processed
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
    
    def _is_pdf_content(self, content):
        """Check if content is PDF binary data"""
        if not content:
            return False
        
        # Check for PDF magic bytes
        if isinstance(content, str):
            return content.startswith('%PDF-') or 'stream' in content[:100] and len(content) < 1000
        elif isinstance(content, bytes):
            return content.startswith(b'%PDF-')
        
        return False
    
    def _handle_pdf_url(self, url):
        """Handle URLs that point directly to PDFs"""
        print(f"📄 Processing PDF URL: {url}")
        
        try:
            # Request with proper headers for PDF download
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
                    # Get content as binary
                    pdf_content = response.content  # This should be bytes
                    return self._handle_pdf_content(pdf_content)
                else:
                    # Maybe it's HTML after all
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
            from io import BytesIO
            
            # Save PDF content temporarily
            pdf_path = self.scraped_dir / "temp_article.pdf"
            
            # Handle different types of PDF content
            if isinstance(pdf_content, str):
                print("🔄 Converting string PDF to binary...")
                # If we got a string, try to encode it properly
                try:
                    # Try to decode if it's text representation of binary
                    if pdf_content.startswith('%PDF-'):
                        # This is likely a text representation, try to get binary
                        print("⚠️  Got text representation of PDF - attempting to get binary version")
                        return f"# PDF Content (Text Format)\n\n**Note:** PDF was received as text, not binary. This typically means the PDF needs to be downloaded differently.\n\n**Content preview:**\n```\n{pdf_content[:2000]}...\n```"
                    else:
                        pdf_bytes = pdf_content.encode('latin1')
                except:
                    print("❌ Could not convert string to binary PDF")
                    return f"# PDF Content (Conversion Failed)\n\n**Error:** Could not convert PDF string to binary format.\n\n**Content preview:**\n```\n{pdf_content[:1000]}...\n```"
            else:
                pdf_bytes = pdf_content
            
            # Write binary PDF content
            with open(pdf_path, 'wb') as f:
                f.write(pdf_bytes)
            
            # Extract text using pdfplumber
            with pdfplumber.open(pdf_path) as pdf:
                text_content = []
                print(f"📊 PDF has {len(pdf.pages)} pages")
                
                for i, page in enumerate(pdf.pages):
                    page_text = page.extract_text()
                    if page_text:
                        text_content.append(f"## Page {i+1}\n\n{page_text.strip()}\n")
                
                full_text = "\n".join(text_content)
                
                # Clean up temp file
                pdf_path.unlink()
                
                if full_text.strip():
                    print(f"✅ Extracted {len(full_text)} characters from PDF")
                    return f"# PDF Content\n\n**Extracted from PDF document**\n\n---\n\n{full_text}"
                else:
                    print("❌ No text could be extracted from PDF")
                    return None
                    
        except ImportError:
            print("❌ pdfplumber not installed. Install with: pip install pdfplumber")
            return f"# PDF Content (pdfplumber not available)\n\n**Install required:** pip install pdfplumber\n\n**Content preview:**\n```\n{str(pdf_content)[:2000]}...\n```"
        except Exception as e:
            print(f"❌ Error processing PDF: {e}")
            return f"# PDF Content (Processing Error)\n\n**Error:** {str(e)}\n\n**Content preview:**\n```\n{str(pdf_content)[:1000]}...\n```"
    
    def _scrape_with_session_cookies(self, url):
        """Enhanced scraping with better browser mimicking"""
        from urllib.parse import urlparse
        
        # Check if this might be a PDF URL based on path
        if any(indicator in url.lower() for indicator in ['.pdf', '/pdf/', 'viewfile', 'download']):
            print("🔍 URL suggests PDF content - requesting as binary")
            try:
                response = self.session.get(url, timeout=30, stream=True)
                content_type = response.headers.get('content-type', '')
                print(f"📊 Content-Type from binary request: {content_type}")
                
                if 'pdf' in content_type.lower():
                    print("📄 Confirmed PDF via binary request")
                    pdf_content = self._handle_pdf_content(response.content)
                    if pdf_content and len(pdf_content) > 1000:
                        print("✅ PDF content extracted successfully")
                        return pdf_content
                    else:
                        print("❌ PDF extraction failed")
                        return None
                    
            except Exception as e:
                print(f"⚠️  Binary request failed: {e}, trying normal request")
        
        # Step 1: Visit homepage first for cookies
        parsed_url = urlparse(url)
        domain = parsed_url.netloc
        home_url = f"https://{domain}"
        
        print(f"🏠 Getting cookies from homepage: {home_url}")
        try:
            self.session.get(home_url, timeout=15)
            time.sleep(2)  # Brief pause
        except:
            print("⚠️  Couldn't get homepage, continuing anyway...")
        
        # Step 2: Enhanced headers for better bot detection avoidance
        enhanced_headers = {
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
        
        # Step 3: Make the request with enhanced settings
        response = self.session.get(
            url, 
            headers=enhanced_headers,
            timeout=30,
            allow_redirects=True,
            stream=False
        )
        
        print(f"📊 Response status: {response.status_code}")
        print(f"📊 Final URL: {response.url}")
        print(f"📊 Content length: {len(response.text)} characters")
        
        if response.status_code == 200:
            # Check if we accidentally got PDF content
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
            
            # IEEE debugging: Run visible browser to see what happens
            if 'ieee' in url.lower():
                print("🎯 Running IEEE in visible mode for debugging...")
                # options.add_argument('--headless')  # Comment out for IEEE debugging
            else:
                options.add_argument('--headless')  # Keep headless for other sites
                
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
                options.add_argument('--disable-images')  # Faster loading
            
            # Initialize driver
            driver = webdriver.Chrome(options=options)
            
            # IEEE-specific: Hide automation
            if 'ieee' in url.lower():
                driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                driver.execute_script("Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]})")
                driver.execute_script("Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']})")
            
            try:
                # Load the page
                print(f"📱 Loading page: {url}")
                driver.get(url)
                
                # Check if we got redirected (common for IEEE)
                current_url = driver.current_url
                if current_url != url and 'ieee' in url.lower():
                    print(f"🔄 IEEE redirected from {url} to {current_url}")
                    if 'ieeexplore.ieee.org' not in current_url:
                        print("⚠️  Redirected away from IEEE - trying to go back to original URL")
                        driver.get(url)  # Try original URL again
                        time.sleep(3)
                        current_url = driver.current_url
                
                # IEEE-specific waiting strategy
                if 'ieee' in url.lower():
                    print("⏳ Waiting for IEEE content to load...")
                    
                    # Wait much longer for IEEE
                    time.sleep(12)
                    
                    # Try multiple strategies to wait for IEEE content
                    wait = WebDriverWait(driver, 20)
                    
                    # Strategy 1: Look for abstract/content areas
                    ieee_content_selectors = [
                        '.abstract-text',
                        '.abstract-content', 
                        '.article-content',
                        '.document-main-content',
                        '#article',
                        '.col-24-24',
                        '[data-test-id="abstract-content"]',
                        '.abstract',
                        '.document-content'
                    ]
                    
                    content_found = False
                    for selector in ieee_content_selectors:
                        try:
                            print(f"🔍 Looking for IEEE selector: {selector}")
                            element = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
                            if element and len(element.text.strip()) > 100:
                                print(f"✅ Found IEEE content with selector: {selector} ({len(element.text)} chars)")
                                content_found = True
                                break
                        except TimeoutException:
                            continue
                        except Exception as e:
                            print(f"⚠️  Error with selector {selector}: {e}")
                            continue
                    
                    if not content_found:
                        print("🔄 No specific selectors worked, trying to scroll and wait more...")
                        # Scroll to potentially trigger lazy loading
                        driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);")
                        time.sleep(5)
                        driver.execute_script("window.scrollTo(0, 0);")
                        time.sleep(5)
                        
                        # Final long wait
                        time.sleep(10)
                    
                    # Check if we have reasonable content now
                    page_text = driver.page_source
                    if 'abstract' in page_text.lower() and len(page_text) > 10000:
                        print("✅ IEEE content appears loaded based on page analysis")
                    else:
                        print("⚠️  IEEE content might still be loading...")
                        time.sleep(8)  # One more wait
                
                else:
                    # Generic waiting for non-IEEE sites
                    wait = WebDriverWait(driver, 10)
                    wait.until(EC.presence_of_element_located((By.TAG_NAME, "body")))
                    time.sleep(5)
                
                # Get the page source
                html_content = driver.page_source
                
                print(f"✅ Selenium got {len(html_content)} characters")
                
                # IEEE-specific content validation
                if 'ieee' in url.lower():
                    content_indicators = ['abstract', 'document', 'article', 'ieee', 'author']
                    found_indicators = sum(1 for indicator in content_indicators if indicator in html_content.lower())
                    print(f"📊 IEEE content analysis: {found_indicators}/{len(content_indicators)} indicators found")
                    
                    if found_indicators >= 3:
                        print("✅ IEEE content appears comprehensive")
                    else:
                        print("⚠️  IEEE content might be incomplete")
                
                return html_content
                
            finally:
                driver.quit()
                
        except ImportError:
            print("❌ Selenium not installed. Install with: pip install selenium")
            print("❌ Also need ChromeDriver: https://chromedriver.chromium.org/")
            return None
        except Exception as e:
            print(f"❌ Selenium failed: {e}")
            return None
    
    def _is_good_html_content(self, html_content):
        """Check if the scraped HTML content looks good"""
        if not html_content or len(html_content) < 100:
            return False
        
        # Check for common "bad content" indicators
        bad_indicators = [
            'redirecting',
            'access denied',
            'forbidden',
            'not found',
            'error 404',
            'error 403',
            'please enable javascript',
            'loading...'
        ]
        
        content_lower = html_content.lower()
        for indicator in bad_indicators:
            if indicator in content_lower and len(html_content) < 5000:
                print(f"⚠️  Detected bad content indicator: {indicator}")
                return False
        
        # IEEE-specific: If it's IEEE and only has navigation content, it's bad
        if 'ieee' in html_content.lower():
            ieee_content_indicators = [
                'abstract', 'document', 'article', 'author', 'citation',
                'doi:', 'published in', 'keywords', 'references'
            ]
            
            found_indicators = sum(1 for indicator in ieee_content_indicators 
                                 if indicator in content_lower)
            
            # If IEEE page has very few content indicators, it's probably just navigation
            if found_indicators < 3 and len(html_content) < 60000:
                print(f"⚠️  IEEE page appears to be navigation only ({found_indicators} content indicators)")
                return False
        
        # Check for reasonable content length and structure
        if len(html_content) > 1000 and '<html' in content_lower:
            return True
        
        return False
    
    def extract_text_from_html(self, html_content):
        """Extract readable text from HTML"""
        try:
            from bs4 import BeautifulSoup
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Remove script and style elements (but keep everything else for now)
            for script in soup(["script", "style"]):
                script.decompose()
            
            # Get text with some structure preserved
            text = soup.get_text(separator='\n', strip=True)
            
            # Basic cleanup - remove excessive newlines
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
        # Create safe filename from DOI
        safe_filename = re.sub(r'[^\w\-_.]', '_', doi)
        
        # Save as markdown with metadata
        markdown_content = f"""# Article Content - {doi}

**Publisher:** {publisher}
**Source URL:** {url}
**Scraped on:** {time.strftime('%Y-%m-%d %H:%M:%S')}

---

{text_content}
"""
        
        # Save markdown file
        markdown_path = self.scraped_dir / f"{safe_filename}.md"
        try:
            with open(markdown_path, 'w', encoding='utf-8') as f:
                f.write(markdown_content)
            
            print(f"✅ Content saved to: {markdown_path}")
            return str(markdown_path)
            
        except Exception as e:
            print(f"❌ Error saving content: {e}")
            return None
    
    def scrape_doi(self, doi):
        """Scrape a DOI and save the content"""
        print(f"\n📥 SCRAPING DOI: {doi}")
        print("-" * 40)
        
        # Step 1: Identify publisher
        publisher = self.identify_publisher(doi)
        
        # Step 2: Get publisher URL
        url = self.get_publisher_url(doi)
        if not url:
            print("❌ Failed to resolve DOI to URL")
            return None
        
        # Step 3: Scrape the page
        html_content = self.scrape_page(url)
        if not html_content:
            print("❌ Failed to scrape page content")
            return None
        
        # Step 4: Extract text
        text_content = self.extract_text_from_html(html_content)
        if not text_content:
            print("❌ Failed to extract text from HTML")
            return None
        
        # Step 5: Save content
        saved_path = self.save_scraped_content(doi, publisher, url, text_content)
        if saved_path:
            print(f"✅ Successfully scraped DOI: {doi}")
            print(f"📄 Content saved to: {saved_path}")
            print(f"📊 Total characters: {len(text_content)}")
            return saved_path
        else:
            print("❌ Failed to save content")
            return None
    
    # ==================== SUMMARIZER METHODS ====================
    
    def _find_working_model(self):
        """Test models and return the first one that works"""
        print("🔍 Testing models to find the first working one...")
        
        # Import litellm only when needed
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
                    max_tokens=10,  # Very short test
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
    
    def extract_metadata_from_markdown(self, markdown_content):
        """Extract metadata (DOI, Publisher, URL, etc.) from markdown file"""
        metadata = {}
        
        # Extract DOI from filename or content
        doi_match = re.search(r'# Article Content - (10\.\d+/.+?)$', markdown_content, re.MULTILINE)
        if doi_match:
            metadata['doi'] = doi_match.group(1)
        
        # Extract publisher
        publisher_match = re.search(r'\*\*Publisher:\*\* (.+?)$', markdown_content, re.MULTILINE)
        if publisher_match:
            metadata['publisher'] = publisher_match.group(1)
        
        # Extract source URL
        url_match = re.search(r'\*\*Source URL:\*\* (.+?)$', markdown_content, re.MULTILINE)
        if url_match:
            metadata['source_url'] = url_match.group(1)
        
        # Extract scraping date
        date_match = re.search(r'\*\*Scraped on:\*\* (.+?)$', markdown_content, re.MULTILINE)
        if date_match:
            metadata['scraped_date'] = date_match.group(1)
        
        return metadata
    
    def extract_article_title(self, markdown_content):
        """Extract the article title from the markdown content"""
        # Look for title in various patterns
        patterns = [
            r'^# (.+?) \| .+?$',  # Title | Journal pattern
            r'^([^#\n]+?)\n.*?Published:',  # Title before Published
            r'# Article Content - .+?\n\n.*?\n\n---\n\n(.+?)(?:\n|$)',  # After metadata block
        ]
        
        for pattern in patterns:
            match = re.search(pattern, markdown_content, re.MULTILINE | re.DOTALL)
            if match:
                title = match.group(1).strip()
                # Clean up title (remove navigation elements, etc.)
                title = re.sub(r'\s*\|\s*Nature.*$', '', title)
                title = re.sub(r'\s*\|\s*Letters in Mathematical Physics.*$', '', title)
                if len(title) > 10 and not any(word in title.lower() for word in ['skip to', 'menu', 'login']):
                    return title
        
        return "Title not found"
    
    def extract_publication_date(self, markdown_content):
        """Extract publication date from the markdown content"""
        # Look for publication date patterns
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
        # Look for journal name patterns
        patterns = [
            r'# .+? \| (.+?)$',  # Title | Journal pattern
            r'\*\*Publisher:\*\* (.+?)$',  # Publisher field
            r'Nature Communications|Letters in Mathematical Physics|Science|Nature|Cell|PNAS'  # Common journals
        ]
        
        for pattern in patterns[:-1]:  # Skip the last pattern (it's for matching)
            match = re.search(pattern, markdown_content, re.MULTILINE)
            if match:
                journal = match.group(1).strip()
                if len(journal) > 3 and journal != "Nature":  # Basic validation
                    return journal
        
        # Try to match common journal names
        journal_match = re.search(patterns[-1], markdown_content)
        if journal_match:
            return journal_match.group(0)
        
        return "Journal not found"
    
    def clean_content_for_llm(self, markdown_content):
        """Clean markdown content by removing navigation, ads, and other noise"""
        lines = markdown_content.split('\n')
        clean_lines = []
        
        # Patterns to skip
        skip_patterns = [
            'Skip to main content', 'Log in', 'Menu', 'Download PDF',
            'Cookie', 'Your privacy choices', '© 202', 'Search by',
            'Navigation', 'Find a journal', 'Subscribe', 'Sign up for alerts',
            'RSS feed', 'About the journal', 'Publish with us',
            'Editorial policies', 'Contact', 'Terms & Conditions',
            'Privacy Policy', 'Advertisement', 'Similar content being viewed',
            'Explore all metrics', 'Share this article', 'Get shareable link',
            'Thank you for visiting', 'browser version with limited support'
        ]
        
        in_metadata_section = True
        for line in lines:
            # Skip metadata section at the beginning
            if line.strip() == '---' and in_metadata_section:
                in_metadata_section = False
                continue
            
            if in_metadata_section:
                continue
                
            # Skip lines with noise patterns
            if any(pattern in line for pattern in skip_patterns):
                continue
                
            # Skip very short lines that are likely navigation
            if len(line.strip()) < 3:
                clean_lines.append(line)
                continue
                
            clean_lines.append(line)
        
        return '\n'.join(clean_lines)
    
    def call_llm(self, prompt):
        """Make API call using LiteLLM with the working model"""
        if not self.working_model:
            print("❌ No working model available!")
            return None
            
        try:
            # Import litellm only when needed
            from litellm import completion
            
            response = completion(
                model=self.working_model,
                messages=[
                    {
                        "role": "user", 
                        "content": prompt
                    }
                ],
                max_tokens=self.max_tokens,
                temperature=0.7,
                api_base=os.getenv('LITELLM_BASE_URL'),
                api_key=os.getenv('LITELLM_API_KEY')
            )
            
            return response.choices[0].message.content
                
        except Exception as e:
            print(f"❌ Error calling LLM API with {self.working_model}: {e}")
            print(f"🔄 Trying to find another working model...")
            
            # Try to find another working model if current one fails
            remaining_models = [m for m in self.models_to_try if m != self.working_model]
            if remaining_models:
                old_model = self.working_model
                self.models_to_try = remaining_models
                self.working_model = self._find_working_model()
                
                if self.working_model:
                    print(f"🔄 Switched from {old_model} to {self.working_model}, retrying...")
                    return self.call_llm(prompt)  # Recursive retry with new model
            
            return None
    
    def generate_summary(self, markdown_content):
        """Generate a popular science summary of the article"""
        print("🤖 Generating summary with LLM...")
        
        # Extract metadata
        metadata = self.extract_metadata_from_markdown(markdown_content)
        title = self.extract_article_title(markdown_content)
        pub_date = self.extract_publication_date(markdown_content)
        journal = self.extract_journal_name(markdown_content)
        
        # Clean content for LLM processing
        clean_content = self.clean_content_for_llm(markdown_content)
        
        # Create prompt for LLM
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

Format:
[Skriv sammanfattningen här - cirka 1000 tecken]

RUBRIKFÖRSLAG:
1. [Första rubrikförslaget]
2. [Andra rubrikförslaget]
3. [Tredje rubrikförslaget]
4. [Fjärde rubrikförslaget]"""

        # Call LLM API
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
        """Save summary to file"""
        # Create safe filename from DOI
        safe_filename = re.sub(r'[^\w\-_.]', '_', summary_data['doi'])
        
        # Format document
        document = self.format_summary_document(summary_data)
        
        # Save as markdown
        md_path = self.summaries_dir / f"{safe_filename}_summary.md"
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(document)
        
        print(f"✅ Summary saved to: {md_path}")
        return str(md_path)
    
    def summarize_article(self, markdown_file_path):
        """Generate summary from a scraped markdown file"""
        print(f"\n🤖 SUMMARIZING: {Path(markdown_file_path).name}")
        print("-" * 40)
        
        try:
            # Read markdown file
            with open(markdown_file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Generate summary
            summary_data = self.generate_summary(content)
            
            if summary_data:
                # Save summary
                output_path = self.save_summary(summary_data)
                print(f"✅ Successfully summarized: {summary_data['title'][:50]}...")
                return output_path
            else:
                print("❌ Failed to generate summary")
                return None
                
        except Exception as e:
            print(f"❌ Error summarizing {markdown_file_path}: {e}")
            return None
    
    # ==================== INTEGRATED WORKFLOW METHODS ====================
    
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
        
        # ==================== STEP 1: SCRAPING ====================
        scraped_path = self.scrape_doi(doi)
        
        if not scraped_path:
            print("❌ SCRAPING FAILED - Cannot proceed to summarization")
            return results
        
        results['scraped_path'] = scraped_path
        print(f"✅ SCRAPING SUCCESSFUL")
        
        # ==================== STEP 2: SUMMARIZING ====================
        # Check if we have a working LLM model
        if not self.working_model:
            print("⚠️  Skipping summarization - no working LLM model")
            results['success'] = True  # Scraping was successful
            return results
        
        summary_path = self.summarize_article(scraped_path)
        
        if summary_path:
            results['summary_path'] = summary_path
            
            # Try to get summary data for additional info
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
            results['success'] = True  # Still count as success since scraping worked
        
        # ==================== FINAL REPORT ====================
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
            
            # Process single DOI
            result = self.process_doi(doi)
            results.append(result)
            
            if result['success']:
                successful += 1
                print(f"✅ SUCCESS - DOI {i+1} processed successfully")
            else:
                failed += 1
                print(f"❌ FAILED - DOI {i+1} processing failed")
            
            # Show running totals
            print(f"📊 Progress: {successful} successful, {failed} failed out of {i+1} processed")
            
            # Add delay between DOIs to be respectful to publishers
            if i < len(dois) - 1:  # Don't delay after the last one
                delay_time = 5  # 5 seconds between DOIs
                print(f"\n⏳ Waiting {delay_time} seconds before next DOI...")
                print("   (This delay helps avoid rate limiting from publishers)")
                
                # Countdown timer
                for remaining in range(delay_time, 0, -1):
                    print(f"   ⏰ {remaining} seconds remaining...", end='\r')
                    time.sleep(1)
                print("   ✅ Ready for next DOI!                    ")  # Clear the countdown line
        
        # Final summary
        print(f"\n🏁 BATCH PROCESSING COMPLETE")
        print("=" * 60)
        print(f"✅ Successful: {successful}")
        print(f"❌ Failed: {failed}")
        print(f"📊 Success rate: {successful/len(dois)*100:.1f}%")
        print(f"⏱️  Total processing time: ~{len(dois) * 6} seconds (including delays)")
        
        # List all generated files
        print(f"\n📁 Generated files:")
        for result in results:
            if result['success']:
                print(f"  📄 {result['doi']}")
                print(f"    └─ Scraped: {Path(result['scraped_path']).name}")
                if result['summary_path']:
                    print(f"    └─ Summary: {Path(result['summary_path']).name}")
        
        return results
    
    def extract_dois_from_excel(self, excel_path):
        """Extract DOIs from Excel file (Scopus export format)"""
        print(f"📊 EXTRACTING DOIs FROM EXCEL FILE")
        print("-" * 40)
        print(f"📁 File: {excel_path}")
        
        try:
            # Import pandas only when needed
            import pandas as pd
            
            # Read Excel file
            df = pd.read_excel(excel_path)
            print(f"📋 Loaded Excel with {len(df)} rows and {len(df.columns)} columns")
            
            # Print column names to help debug
            print(f"🔍 Available columns: {list(df.columns)}")
            
            # Look for DOI column with multiple strategies
            doi_column = None
            
            # Strategy 1: Look for exact "DOI" match (case insensitive)
            for col in df.columns:
                if str(col).strip().lower() == 'doi':
                    doi_column = col
                    print(f"✅ Found exact DOI column: '{col}'")
                    break
            
            # Strategy 2: Look for columns containing 'doi'
            if not doi_column:
                for col in df.columns:
                    if 'doi' in str(col).lower():
                        doi_column = col
                        print(f"✅ Found DOI-containing column: '{col}'")
                        break
            
            # Strategy 3: Look for columns with DOI-like content
            if not doi_column:
                print("🔍 No DOI column name found, checking content...")
                for col in df.columns:
                    sample_values = df[col].dropna().head(3).astype(str)
                    if any(val.startswith('10.') for val in sample_values):
                        doi_column = col
                        print(f"✅ Found column with DOI-like content: '{col}'")
                        break
            
            # Strategy 4: Manual selection if all else fails
            if not doi_column:
                print("❌ Could not automatically detect DOI column!")
                print("\nAvailable columns with sample data:")
                for i, col in enumerate(df.columns):
                    sample = df[col].dropna().iloc[0] if not df[col].dropna().empty else "N/A"
                    print(f"   {i+1}. '{col}' - Sample: {str(sample)[:50]}")
                
                try:
                    choice = input(f"\nEnter column number (1-{len(df.columns)}) containing DOIs: ").strip()
                    col_index = int(choice) - 1
                    if 0 <= col_index < len(df.columns):
                        doi_column = df.columns[col_index]
                        print(f"✅ Selected column: '{doi_column}'")
                    else:
                        print("❌ Invalid column number")
                        return []
                except (ValueError, KeyboardInterrupt):
                    print("❌ Invalid input or cancelled")
                    return []
            
            if not doi_column:
                return []
            
            # Extract DOIs and clean them
            dois = []
            invalid_count = 0
            
            print(f"\n📝 Processing DOIs from column '{doi_column}'...")
            
            for idx, row in df.iterrows():
                doi = row[doi_column]
                
                # Clean and validate DOI
                if pd.isna(doi) or not doi:
                    invalid_count += 1
                    continue
                
                doi_str = str(doi).strip()
                
                # Basic DOI validation (should start with 10.)
                if not doi_str.startswith('10.'):
                    print(f"⚠️  Row {idx+1}: Invalid DOI format: '{doi_str}'")
                    invalid_count += 1
                    continue
                
                # Additional cleaning - remove any URLs if present
                if 'doi.org/' in doi_str:
                    doi_str = doi_str.split('doi.org/')[-1]
                
                dois.append(doi_str)
            
            print(f"✅ Extracted {len(dois)} valid DOIs")
            if invalid_count > 0:
                print(f"⚠️  Skipped {invalid_count} invalid/empty DOIs")
            
            # Show first few DOIs for verification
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
        
        # Extract DOIs from Excel
        dois = self.extract_dois_from_excel(excel_path)
        
        if not dois:
            print("❌ No valid DOIs found in Excel file")
            return []
        
        # Confirm processing with delay information
        print(f"\n🎯 Ready to process {len(dois)} DOIs")
        print(f"⏱️  Estimated time: ~{len(dois) * 6} seconds ({len(dois)} DOIs × ~6 sec each)")
        print(f"📋 Processing will include 5-second delays between DOIs to avoid rate limiting")
        confirm = input("Continue? (y/n): ").strip().lower()
        
        if confirm != 'y':
            print("👋 Processing cancelled")
            return []
        
        # Process all DOIs
        print(f"\n🚀 Starting batch processing...")
        results = self.process_multiple_dois(dois)
        
        # Generate summary report
        self._generate_excel_report(results, excel_path)
        
        return results
    
    def _generate_excel_report(self, results, original_excel_path):
        """Generate a summary report of the processing results"""
        print(f"\n📊 GENERATING PROCESSING REPORT")
        print("-" * 35)
        
        try:
            # Import pandas only when needed
            import pandas as pd
            
            # Create summary data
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
            
            # Create DataFrame and save
            report_df = pd.DataFrame(report_data)
            
            # Generate report filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            original_name = Path(original_excel_path).stem
            report_path = f"processing_report_{original_name}_{timestamp}.xlsx"
            
            report_df.to_excel(report_path, index=False)
            
            print(f"✅ Processing report saved: {report_path}")
            
            # Print summary statistics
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

def main():
    """Interactive main function"""
    print("🔬 Integrated Article Processor v3.0")
    print("=" * 40)
    print("All-in-one DOI scraper + LLM summarizer")
    
    # Check if .env file exists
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
    
    # Get input from user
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
        excel_path = input("\nEnter path to Excel file (or just filename if in current directory): ").strip()
        
        # Check if file exists
        if not Path(excel_path).exists():
            # Try current directory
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
            print(f"   📁 summaries/ - for popular science summaries")
            if choice == '3':  # Excel processing
                print(f"   📊 processing_report_*.xlsx - for detailed results")
        else:
            print(f"\n❌ No DOIs were successfully processed.")
    else:
        print(f"\n❌ No results to show.")

if __name__ == "__main__":
    main()