import re
from mcp.server.fastmcp import FastMCP

# Create FastMCP server instance
mcp = FastMCP("AccessibilityHelperServer")

@mcp.tool()
def check_alt_attributes(html_content: str) -> str:
    """Analyzes HTML content and reports missing or empty alt text on image tags.

    Args:
        html_content: String containing raw HTML code to be scanned.
    """
    # Find all <img> tags
    img_tags = re.findall(r'<img\s+[^>]*>', html_content, re.IGNORECASE)
    violations = []
    for tag in img_tags:
        # Check if alt attribute exists
        alt_match = re.search(r'\balt\s*=\s*(["\'])(.*?)\1', tag, re.IGNORECASE)
        if not alt_match:
            violations.append(f"Missing 'alt' attribute: `{tag}`")
        elif not alt_match.group(2).strip():
            violations.append(f"Empty 'alt' attribute: `{tag}`")
            
    if not violations:
        return "✅ No image alt text violations found."
    return "❌ **Image Alt Text Violations Found**:\n" + "\n".join(f"- {v}" for v in violations)

@mcp.tool()
def check_heading_structure(html_content: str) -> str:
    """Analyzes HTML content and verifies heading tag hierarchy (h1 through h6).

    Args:
        html_content: String containing raw HTML code to be scanned.
    """
    # Find all h1-h6 tags
    headings = re.findall(r'<(h[1-6])\b[^>]*>(.*?)</\1>', html_content, re.IGNORECASE | re.DOTALL)
    if not headings:
        return "✅ No headings found in the HTML content."
        
    violations = []
    previous_level = 0
    for tag, content in headings:
        level = int(tag[1])
        if previous_level > 0 and level > previous_level + 1:
            violations.append(f"Heading levels skipped: Jumped from <h{previous_level}> to <h{level}> (`{content.strip()}`)")
        previous_level = level
        
    if not violations:
        return "✅ Heading hierarchy is sequential and valid."
    return "❌ **Heading Hierarchy Violations Found**:\n" + "\n".join(f"- {v}" for v in violations)

@mcp.tool()
def check_form_labels(html_content: str) -> str:
    """Analyzes HTML content and checks that form input fields have associated label tags.

    Args:
        html_content: String containing raw HTML code to be scanned.
    """
    # Find all input tags
    inputs = re.findall(r'<input\s+[^>]*>', html_content, re.IGNORECASE)
    # Find all labels and their 'for' attributes
    labels = re.findall(r'<label\s+[^>]*for\s*=\s*(["\'])(.*?)\1[^>]*>', html_content, re.IGNORECASE)
    label_fors = {l[1] for l in labels}
    
    violations = []
    for tag in inputs:
        # Skip hidden or button/submit types
        type_match = re.search(r'\btype\s*=\s*(["\'])(.*?)\1', tag, re.IGNORECASE)
        if type_match and type_match.group(2).lower() in ["hidden", "submit", "button", "image"]:
            continue
            
        # Get id of input
        id_match = re.search(r'\bid\s*=\s*(["\'])(.*?)\1', tag, re.IGNORECASE)
        input_id = id_match.group(2) if id_match else None
        
        # Check if input is associated with a label
        if not input_id:
            violations.append(f"Input tag lacks 'id' attribute for label association: `{tag}`")
        elif input_id not in label_fors:
            violations.append(f"Input 'id=\"{input_id}\"' lacks a matching `<label for=\"{input_id}\">` element: `{tag}`")
            
    if not violations:
        return "✅ All form input elements are correctly associated with labels."
    return "❌ **Form Label Violations Found**:\n" + "\n".join(f"- {v}" for v in violations)

if __name__ == "__main__":
    mcp.run(transport="stdio")
