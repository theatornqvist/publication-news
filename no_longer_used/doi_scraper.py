import requests
import time
from urllib.parse import urlparse
from pathlib import Path
import re

class SimpleDOIScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
        })
        
        # Create output directory
        self.output_dir = Path("scraped_html")
        self.output_dir.mkdir(exist_ok=True)
    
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
            pdf_path = self.output_dir / "temp_article.pdf"
            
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
    
    def save_content(self, doi, publisher, url, text_content):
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
        markdown_path = self.output_dir / f"{safe_filename}.md"
        try:
            with open(markdown_path, 'w', encoding='utf-8') as f:
                f.write(markdown_content)
            
            print(f"✅ Content saved to: {markdown_path}")
            return str(markdown_path)
            
        except Exception as e:
            print(f"❌ Error saving content: {e}")
            return None
    
    def process_doi(self, doi):
        """Main function to process a DOI"""
        print(f"\n🚀 Processing DOI: {doi}")
        print("=" * 50)
        
        # Step 1: Identify publisher
        publisher = self.identify_publisher(doi)
        
        # Step 2: Get publisher URL
        url = self.get_publisher_url(doi)
        if not url:
            print("❌ Failed to resolve DOI to URL")
            return False
        
        # Step 3: Scrape the page
        html_content = self.scrape_page(url)
        if not html_content:
            print("❌ Failed to scrape page content")
            return False
        
        # Step 4: Extract text
        text_content = self.extract_text_from_html(html_content)
        if not text_content:
            print("❌ Failed to extract text from HTML")
            return False
        
        # Step 5: Save content
        saved_path = self.save_content(doi, publisher, url, text_content)
        if saved_path:
            print(f"\n🎉 Successfully processed DOI: {doi}")
            print(f"📄 Content saved to: {saved_path}")
            print(f"📊 Total characters: {len(text_content)}")
            return True
        else:
            print("❌ Failed to save content")
            return False

def main():
    """Main function"""
    print("🔬 Simple DOI Scraper")
    print("=" * 30)
    
    scraper = SimpleDOIScraper()
    
    # Get DOI from user
    doi = input("\n📝 Enter DOI to scrape: ").strip()
    
    if not doi:
        print("❌ No DOI provided")
        return
    
    # Process the DOI
    success = scraper.process_doi(doi)
    
    if success:
        print(f"\n✅ Success! Check the '{scraper.output_dir}' folder for results.")
    else:
        print("\n❌ Failed to process DOI.")

if __name__ == "__main__":
    main()