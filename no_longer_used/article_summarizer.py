import re
import os
from pathlib import Path
from datetime import datetime
import time
from litellm import completion
from dotenv import load_dotenv

class ArticleSummarizer:
    def __init__(self, models_to_try=None):
        """
        Initialize the ArticleSummarizer with LiteLLM integration
        """
        # Load environment variables from .env file
        load_dotenv()
        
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
        
    def extract_metadata_from_markdown(self, markdown_content):
        """
        Extract metadata (DOI, Publisher, URL, etc.) from markdown file
        """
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
        """
        Extract the article title from the markdown content
        """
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
        """
        Extract publication date from the markdown content
        """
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
        """
        Extract journal/publication name from the markdown content
        """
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
        """
        Clean markdown content by removing navigation, ads, and other noise
        """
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
    
    def _find_working_model(self):
        """
        Test models and return the first one that works
        """
        print("🔍 Testing models to find the first working one...")
        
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
    
    def call_llm(self, prompt):
        """
        Make API call using LiteLLM with the working model
        """
        if not self.working_model:
            print("❌ No working model available!")
            return None
            
        try:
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
        """
        Generate a popular science summary of the article
        """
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

ARTIKEL ATT SAMMANFATTA:
{clean_content[:8000]}  

Skriv sammanfattningen direkt utan inledande text eller rubriker. Håll dig till cirka 1000 tecken."""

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
        """
        Format the summary into a readable document
        """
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
    
    def save_summary(self, summary_data, output_dir="summaries"):
        """
        Save summary to file
        """
        # Create output directory
        output_path = Path(output_dir)
        output_path.mkdir(exist_ok=True)
        
        # Create safe filename from DOI
        safe_filename = re.sub(r'[^\w\-_.]', '_', summary_data['doi'])
        
        # Format document
        document = self.format_summary_document(summary_data)
        
        # Save as markdown
        md_path = output_path / f"{safe_filename}_summary.md"
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(document)
        
        print(f"✅ Summary saved to: {md_path}")
        return str(md_path)
    
    def process_single_article(self, markdown_file_path):
        """
        Process a single markdown file and generate summary
        """
        print(f"\n📄 Processing: {markdown_file_path}")
        
        try:
            # Read markdown file
            with open(markdown_file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Generate summary
            summary_data = self.generate_summary(content)
            
            if summary_data:
                # Save summary
                output_path = self.save_summary(summary_data)
                print(f"🎉 Successfully processed: {summary_data['title'][:50]}...")
                return output_path
            else:
                print("❌ Failed to generate summary")
                return None
                
        except Exception as e:
            print(f"❌ Error processing {markdown_file_path}: {e}")
            return None
    
    def process_multiple_articles(self, markdown_files):
        """
        Process multiple markdown files
        """
        print(f"🚀 Processing {len(markdown_files)} articles...")
        
        successful = []
        failed = []
        
        for i, file_path in enumerate(markdown_files):
            print(f"\n--- Article {i+1}/{len(markdown_files)} ---")
            
            result = self.process_single_article(file_path)
            
            if result:
                successful.append(result)
            else:
                failed.append(file_path)
            
            # Add small delay to be respectful to API
            time.sleep(1)
        
        print(f"\n📊 Processing complete!")
        print(f"✅ Successful: {len(successful)}")
        print(f"❌ Failed: {len(failed)}")
        
        return successful, failed

def main():
    """
    Example usage with automatic model selection
    """
    # Check if .env file exists
    if not Path('.env').exists():
        print("⚠️  Warning: .env file not found!")
        print("Create a .env file with:")
        print("LITELLM_BASE_URL=your-base-url")
        print("LITELLM_API_KEY=your-api-key")
        return
    
    # Create summarizer - it will automatically test and select the first working model
    summarizer = ArticleSummarizer()
    
    # Check if we found a working model
    if not summarizer.working_model:
        print("❌ No working models found. Check your LiteLLM proxy configuration.")
        return
    
    # Example: Process a single article
    markdown_file = "scraped_html/10.1007_s11005-025-01938-9.md"
    
    if Path(markdown_file).exists():
        result = summarizer.process_single_article(markdown_file)
        if result:
            print(f"\n🎉 Summary saved to: {result}")
    else:
        print(f"❌ File not found: {markdown_file}")
        print("Available files:")
        scraped_dir = Path("scraped_html")
        if scraped_dir.exists():
            for file in scraped_dir.glob("*.md"):
                print(f"  - {file}")
        else:
            print("  - No scraped_html directory found")

if __name__ == "__main__":
    main()