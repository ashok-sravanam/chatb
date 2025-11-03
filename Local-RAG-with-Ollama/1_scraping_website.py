#################################################################################################################################################################
###############################   WEB SCRAPER FOR SKYTRANSPORT SOLUTIONS   #####################################################################################
#################################################################################################################################################################

from dotenv import load_dotenv
import os
import requests
import json
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import time

load_dotenv()

# Get the directory where this script is located
script_dir = os.path.dirname(os.path.abspath(__file__))

# Base URL for SkyTransport Solutions
BASE_URL = "https://skytransportsolutions.com"

# Set to track visited URLs to avoid duplicates
visited_urls = set()

# List to store scraped data
scraped_data = []

# Explicit list of important pages to ensure they're scraped (from chat logs)
ESSENTIAL_PAGES = [
    "/",
    "/soi-filing.html",
    "/business-formation.html",
    "/ein-application.html",
    "/corp-llc-filing.html",
    "/f2553-filing.html",
    "/dot-mc-compliance.html",
    "/dot-mc-registration.html",
    "/dot-safety-audit.html",
    "/ifta.html",
    "/irp.html",
    "/driver-qualification-files.html",
    "/carb-compliance.html",
    "/mcs-150-filing.html",
    "/state-permits.html",
    "/start-company.html",
    "/maintain-business.html",
    "/large-fleet-solutions.html",
    "/services.html",
    "/faq.html",
    "/about-us.html",
    "/meet-team.html",
    "/Meet-team.html",  # Try both variations
    "/history-about.html",
    "/support.html",
    "/glossary.html",
    "/privacy-policy.html",
    "/terms-of-service.html",
    "/contact.html",
    "/compliance-support.html",
    "/ifta-irp-setup.html",
    "/california-permits.html",
    "/California-permits.html",  # Try both variations
    "/onsite-bit-inspection.html",
    "/kentucky-permit.html",
    "/new-mexico-permit.html",
    "/new-york-permit.html",
    "/oregon-permit.html",
    "/connecticut-permit.html",
    "/canada-permits.html",
    "/texas-permit.html",
]

def is_valid_url(url):
    """Check if URL is valid for scraping"""
    parsed = urlparse(url)
    # Only scrape URLs from the same domain
    return parsed.netloc == urlparse(BASE_URL).netloc and parsed.scheme in ['http', 'https']

def clean_text(text):
    """Clean and normalize text content"""
    if not text:
        return ""
    # Remove extra whitespace
    text = " ".join(text.split())
    return text.strip()

def extract_main_content(soup):
    """Extract main content from HTML, removing navigation, headers, footers"""
    # Remove script and style elements
    for script in soup(["script", "style", "noscript"]):
        script.decompose()
    
    # Try to find main content area
    main_content = soup.find('main')
    if not main_content:
        main_content = soup.find('article')
    if not main_content:
        main_content = soup.find('div', class_='content')
    if not main_content:
        # Fallback to body but remove header/nav/footer
        main_content = soup.find('body')
        if main_content:
            for tag in main_content.find_all(['header', 'nav', 'footer']):
                tag.decompose()
    
    if main_content:
        # Get text from main content
        text = main_content.get_text(separator='\n', strip=True)
    else:
        # Last resort: get all text
        text = soup.get_text(separator='\n', strip=True)
    
    return clean_text(text)

def scrape_page(url):
    """Scrape a single page and return data"""
    if url in visited_urls:
        return None
    
    if not is_valid_url(url):
        return None
    
    visited_urls.add(url)
    
    try:
        print(f"Scraping: {url}")
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Extract title
        title_tag = soup.find('title')
        title = title_tag.get_text(strip=True) if title_tag else url
        
        # Extract main content
        content = extract_main_content(soup)
        
        if content and len(content) > 50:  # Only save if meaningful content
            return {
                "url": url,
                "title": title,
                "raw_text": content
            }
        else:
            print(f"  Skipping {url}: insufficient content")
            return None
            
    except requests.exceptions.RequestException as e:
        print(f"  Error scraping {url}: {e}")
        return None
    except Exception as e:
        print(f"  Error processing {url}: {e}")
        return None

def find_all_links(soup, base_url):
    """Find all internal links on a page"""
    links = set()
    for link in soup.find_all('a', href=True):
        href = link['href']
        # Convert relative URLs to absolute
        absolute_url = urljoin(base_url, href)
        # Remove fragments (#)
        absolute_url = absolute_url.split('#')[0]
        if is_valid_url(absolute_url):
            links.add(absolute_url)
    return links

def crawl_website(start_url, max_pages=200):
    """Crawl the website starting from start_url"""
    to_visit = [start_url]
    
    while to_visit and len(visited_urls) < max_pages:
        current_url = to_visit.pop(0)
        
        if current_url in visited_urls:
            continue
        
        # Scrape the page
        page_data = scrape_page(current_url)
        if page_data:
            scraped_data.append(page_data)
        
        # Find links to visit next
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            response = requests.get(current_url, headers=headers, timeout=10)
            soup = BeautifulSoup(response.content, 'html.parser')
            links = find_all_links(soup, current_url)
            
            # Add new links to visit list
            for link in links:
                if link not in visited_urls and link not in to_visit:
                    to_visit.append(link)
        
        except Exception as e:
            print(f"  Error finding links on {current_url}: {e}")
        
        # Rate limiting - be respectful
        time.sleep(1)
        
        print(f"Progress: {len(scraped_data)} pages scraped, {len(to_visit)} pages in queue")

def main():
    """Main function to scrape website and save data"""
    print("=" * 80)
    print("SkyTransport Solutions Website Scraper - Enhanced Version")
    print("=" * 80)
    print(f"Starting from: {BASE_URL}")
    print()
    
    # First, scrape essential pages explicitly
    print("Step 1: Scraping essential pages from explicit list...")
    for page_path in ESSENTIAL_PAGES:
        full_url = urljoin(BASE_URL, page_path)
        if full_url not in visited_urls:
            page_data = scrape_page(full_url)
            if page_data:
                scraped_data.append(page_data)
            time.sleep(1)
    
    print(f"\nScraped {len(scraped_data)} essential pages")
    print()
    
    # Check sitemap
    sitemap_url = urljoin(BASE_URL, '/sitemap.xml')
    try:
        response = requests.get(sitemap_url, timeout=10)
        if response.status_code == 200:
            print("Step 2: Found sitemap.xml, parsing...")
            try:
                soup = BeautifulSoup(response.content, 'xml')
                urls = [loc.text for loc in soup.find_all('loc')]
                print(f"Found {len(urls)} URLs in sitemap")
                
                # Scrape all sitemap URLs
                for url in urls:
                    # Remove fragments
                    url = url.split('#')[0]
                    if url not in visited_urls and is_valid_url(url):
                        page_data = scrape_page(url)
                        if page_data:
                            scraped_data.append(page_data)
                        time.sleep(1)
            except Exception as parse_error:
                print(f"Error parsing sitemap: {parse_error}")
                print("Falling back to crawling from homepage...")
                crawl_website(BASE_URL)
        else:
            print("Step 2: No sitemap found, crawling from homepage...")
            crawl_website(BASE_URL)
    except Exception as e:
        print(f"Sitemap check failed: {e}")
        print("Crawling from homepage...")
        crawl_website(BASE_URL)
    
    # Save data
    output_file = os.getenv("DATASET_STORAGE_FOLDER", "./data/")
    if not os.path.exists(output_file):
        os.makedirs(output_file)
    
    data_file = os.path.join(output_file, "data.txt")
    
    print()
    print(f"Saving {len(scraped_data)} pages to {data_file}...")
    
    with open(data_file, 'w', encoding='utf-8') as f:
        for item in scraped_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')
    
    print(f"Done! Scraped {len(scraped_data)} pages.")
    print(f"Data saved to: {data_file}")
    print("\nPages scraped:")
    for item in scraped_data:
        print(f"  - {item['url']}")

if __name__ == "__main__":
    main()