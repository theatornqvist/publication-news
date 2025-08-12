import requests
import pdfplumber
import re
import time
import os
from urllib.parse import quote, urlparse
from pathlib import Path

class ResearchScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        self.delay = 2  # seconds between requests
        
        # Create output directory
        self.output_dir = Path("scraped_articles")
        self.output_dir.mkdir(exist_ok=True)
    
    def search_chalmers_doi(self, doi):
        """Search for DOI on research.chalmers.se"""
        print(f"🔍 Searching for DOI: {doi}")
        
        # Try different search approaches
        potential_urls = []
        
        # Method 1: Try direct search on Chalmers
        urls1 = self._try_chalmers_search(doi)
        potential_urls.extend(urls1)
        
        # Method 2: Try manual input approach (for testing)
        if not potential_urls:
            urls2 = self._try_manual_approach(doi)
            potential_urls.extend(urls2)
        
        return potential_urls
    
    def _try_chalmers_search(self, doi):
        """Try to search Chalmers research site directly"""
        print("🔄 Trying Chalmers search...")
        
        try:
            # Use the correct Chalmers search URL format
            search_url = f"https://research.chalmers.se/organisation/?tab=&query={quote(doi)}"
            print(f"🔗 Search URL: {search_url}")
            
            response = self.session.get(search_url, timeout=15)
            
            if response.status_code == 200:
                print("✅ Got search results page")
                
                # Method 1: Look for publication links in HTML
                publication_links = re.findall(r'href="(/publication/\d+)"', response.text)
                if publication_links:
                    urls = [f"https://research.chalmers.se{link}" for link in publication_links[:3]]
                    print(f"✅ Found {len(urls)} HTML publication links: {urls}")
                    return urls
                
                # Method 2: Look for publication IDs in JavaScript data
                js_pubids = re.findall(r'"IdentifierCplPubid":\["(\d+)"\]', response.text)
                if js_pubids:
                    urls = [f"https://research.chalmers.se/publication/{pubid}" for pubid in js_pubids[:3]]
                    print(f"✅ Found {len(urls)} JavaScript publication IDs: {urls}")
                    return urls
                
                # Method 3: Look for alternative JavaScript patterns
                alt_pubids = re.findall(r'publication/(\d+)', response.text)
                if alt_pubids:
                    # Remove duplicates and take first 3
                    unique_pubids = list(dict.fromkeys(alt_pubids))[:3]
                    urls = [f"https://research.chalmers.se/publication/{pubid}" for pubid in unique_pubids]
                    print(f"✅ Found {len(urls)} alternative publication IDs: {urls}")
                    return urls
                
                print("⚠️  No publication links found in search results")
                # Debug: save the response to see what we actually got
                with open('debug_search_response.html', 'w', encoding='utf-8') as f:
                    f.write(response.text)
                print("💾 Saved search response to debug_search_response.html for inspection")
            else:
                print(f"⚠️  Search returned status code: {response.status_code}")
                
        except Exception as e:
            print(f"⚠️  Chalmers search failed: {e}")
        
        return []
    
    def _try_manual_approach(self, doi):
        """For testing - allow manual input of publication URL"""
        print(f"\n🤔 Could not find DOI automatically: {doi}")
        print("📝 If you know the Chalmers publication URL, you can enter it manually:")
        print("   Example: https://research.chalmers.se/en/publication/546722")
        print("   Or press Enter to skip this DOI")
        
        manual_url = input("🔗 Enter publication URL (or press Enter to skip): ").strip()
        
        if manual_url and "research.chalmers.se/en/publication/" in manual_url:
            print(f"✅ Using manual URL: {manual_url}")
            return [manual_url]
        
        return []
    
    def extract_publication_id(self, url):
        """Extract publication ID from Chalmers URL"""
        print(f"🔢 Extracting publication ID from: {url}")
        
        # Pattern: https://research.chalmers.se/en/publication/546722
        match = re.search(r'/publication/(\d+)', url)
        if match:
            pub_id = match.group(1)
            print(f"✅ Found publication ID: {pub_id}")
            return pub_id
        
        print("❌ Could not extract publication ID")
        return None
    
    def download_pdf(self, publication_id):
        """Download PDF from Chalmers repository"""
        pdf_url = f"https://research.chalmers.se/publication/{publication_id}/file/{publication_id}_Fulltext.pdf"
        print(f"📄 Attempting to download PDF: {pdf_url}")
        
        try:
            response = self.session.get(pdf_url, timeout=30)
            
            if response.status_code == 200:
                # Save PDF temporarily
                pdf_path = self.output_dir / f"{publication_id}_fulltext.pdf"
                with open(pdf_path, 'wb') as f:
                    f.write(response.content)
                
                print(f"✅ PDF downloaded successfully: {pdf_path}")
                return str(pdf_path)
            
            elif response.status_code == 404:
                print("❌ PDF not available (404)")
                return None
            
            else:
                print(f"❌ Failed to download PDF (Status: {response.status_code})")
                return None
                
        except Exception as e:
            print(f"❌ Error downloading PDF: {e}")
            return None
    
    def extract_text_from_pdf(self, pdf_path):
        """Extract text from PDF using pdfplumber"""
        print(f"📖 Extracting text from: {pdf_path}")
        
        try:
            text_content = []
            
            with pdfplumber.open(pdf_path) as pdf:
                print(f"📊 PDF has {len(pdf.pages)} pages")
                
                for i, page in enumerate(pdf.pages):
                    print(f"Processing page {i+1}/{len(pdf.pages)}")
                    
                    # Extract text
                    page_text = page.extract_text()
                    if page_text:
                        text_content.append(f"--- Page {i+1} ---\n{page_text}\n")
                
            full_text = "\n".join(text_content)
            print(f"✅ Extracted {len(full_text)} characters")
            return full_text
            
        except Exception as e:
            print(f"❌ Error extracting text from PDF: {e}")
            return None
    
    def format_to_markdown(self, text, doi):
        """Format extracted text to markdown"""
        print("📝 Formatting text to markdown...")
        
        if not text:
            return None
        
        # Basic markdown formatting
        markdown_content = f"# Research Article\n\n"
        markdown_content += f"**DOI:** {doi}\n\n"
        markdown_content += f"---\n\n"
        
        # Split into sections and try to identify common academic paper sections
        sections = text.split("--- Page")
        
        for i, section in enumerate(sections):
            if section.strip():
                # Clean up the section
                cleaned_section = re.sub(r'\s+', ' ', section.strip())
                
                # Try to identify section headers
                lines = cleaned_section.split('\n')
                formatted_lines = []
                
                for line in lines:
                    line = line.strip()
                    if not line:
                        continue
                    
                    # Check if line looks like a section header
                    if self._is_likely_header(line):
                        formatted_lines.append(f"\n## {line}\n")
                    else:
                        formatted_lines.append(line)
                
                if i == 0:
                    markdown_content += "\n".join(formatted_lines)
                else:
                    markdown_content += f"\n\n### Page {i}\n\n"
                    markdown_content += "\n".join(formatted_lines)
        
        return markdown_content
    
    def _is_likely_header(self, line):
        """Heuristic to identify section headers"""
        # Common academic paper sections
        headers = [
            'abstract', 'introduction', 'methodology', 'methods', 'results', 
            'discussion', 'conclusion', 'conclusions', 'references', 
            'acknowledgments', 'acknowledgements', 'literature cited',
            'materials and methods', 'experimental setup', 'data analysis'
        ]
        
        line_lower = line.lower().strip()
        
        # Check if it's a common header
        if line_lower in headers:
            return True
        
        # Check if it's short and in caps
        if len(line) < 50 and line.isupper() and len(line.split()) <= 4:
            return True
        
        # Check if it starts with a number (like "1. Introduction")
        if re.match(r'^\d+\.?\s+[A-Z]', line):
            return True
        
        return False
    
    def save_results(self, doi, markdown_content):
        """Save markdown content to file"""
        if not markdown_content:
            print("❌ No content to save")
            return None
        
        # Create safe filename from DOI
        safe_filename = re.sub(r'[^\w\-_.]', '_', doi)
        markdown_path = self.output_dir / f"{safe_filename}.md"
        
        try:
            with open(markdown_path, 'w', encoding='utf-8') as f:
                f.write(markdown_content)
            
            print(f"✅ Markdown saved to: {markdown_path}")
            print(f"📊 Content length: {len(markdown_content)} characters")
            
            return str(markdown_path)
            
        except Exception as e:
            print(f"❌ Error saving markdown: {e}")
            return None
    
    def process_doi(self, doi):
        """Main processing function"""
        print(f"\n🚀 Starting processing for DOI: {doi}")
        print("=" * 50)
        
        # Step 1: Search for DOI on Chalmers
        urls = self.search_chalmers_doi(doi)
        
        if not urls:
            print("❌ Could not find DOI on research.chalmers.se")
            return False
        
        # Step 2: Try each URL found
        for url in urls:
            print(f"\n🔄 Trying URL: {url}")
            
            # Extract publication ID
            pub_id = self.extract_publication_id(url)
            if not pub_id:
                continue
            
            # Download PDF
            pdf_path = self.download_pdf(pub_id)
            if not pdf_path:
                continue
            
            # Extract text
            text_content = self.extract_text_from_pdf(pdf_path)
            if not text_content:
                continue
            
            # Format to markdown
            markdown_content = self.format_to_markdown(text_content, doi)
            if not markdown_content:
                continue
            
            # Save results
            saved_path = self.save_results(doi, markdown_content)
            if saved_path:
                print(f"\n🎉 Successfully processed DOI: {doi}")
                print(f"📄 Results saved to: {saved_path}")
                
                # Clean up PDF file
                try:
                    os.remove(pdf_path)
                    print("🧹 Temporary PDF file cleaned up")
                except:
                    pass
                
                return True
        
        print("❌ Failed to process DOI")
        return False

def main():
    """Main function"""
    print("🔬 Research Article Scraper")
    print("=" * 30)
    
    scraper = ResearchScraper()
    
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
        print(f"\n❌ Failed to scrape article. The article might not be available on research.chalmers.se or might not have a downloadable PDF.")

if __name__ == "__main__":
    main()