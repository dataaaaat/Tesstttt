const HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 11; Mobile) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Safari/537.36",
    "Accept": "*/*",
    "Referer": "https://google.com"
};

// Check if URL belongs to Eporner
function isEpornerUrl(url) {
    try {
        const parsed = new URL(url);
        let domain = parsed.hostname.toLowerCase();
        if (domain.startsWith("www.")) {
            domain = domain.substring(4);
        }
        return domain.includes("eporner");
    } catch (e) {
        return false;
    }
}

// Clean up unescaped URL characters
function cleanUrl(link) {
    return link
        .replace(/\\\//g, "/")
        .replace(/\\u002F/gi, "/")
        .replace(/&amp;/g, "&")
        .replace(/\\/g, "");
}

// Fetch with Retry logic
async function fetchWithRetry(url, maxRetries = 3) {
    for (let attempt = 1; attempt <= maxRetries; attempt++) {
        try {
            console.log(`Attempt ${attempt}/${maxRetries}...`);
            const response = await fetch(url, { headers: HEADERS });
            if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
            return await response.text();
        } catch (error) {
            console.log(`❌ Attempt ${attempt} failed: ${error.message}`);
            if (attempt === maxRetries) throw error;
        }
    }
}

// Main Extraction Logic
async function extractEporner(url) {
    const data = { title: "Unknown", thumbnail: null, qualities: {} };

    try {
        const html = await fetchWithRetry(url, 3);

        // Extract Title
        const titleMatch = html.match(/<title>(.*?)<\/title>/is);
        if (titleMatch && titleMatch[1]) {
            data.title = titleMatch[1].trim();
        }

        // Extract Thumbnail
        const thumbMatch = html.match(/https:\/\/static[^"']+\.jpg/i);
        if (thumbMatch) {
            data.thumbnail = cleanUrl(thumbMatch[0]);
        }

        // Extract Quality Links
        const linkRegex = /https:\/\/[^"']+[0-9]{3,4}p[^"']+\.mp4[^"']*/gi;
        const links = html.match(linkRegex) || [];

        for (let link of links) {
            link = cleanUrl(link);
            const qMatch = link.match(/([0-9]{3,4}p)/);
            if (qMatch) {
                data.qualities[qMatch[1]] = link;
            }
        }
    } catch (e) {
        console.error("Extraction error:", e.message);
    }

    return data;
}

// Sort and filter qualities
function getAllQualities(qualities) {
    const parsed = [];
    for (const [q, link] of Object.entries(qualities)) {
        const m = q.match(/(\d+)p/);
        if (m && link) {
            parsed.push({ num: parseInt(m[1]), link: link });
        }
    }

    // Remove duplicates
    const unique = {};
    for (const item of parsed) {
        unique[item.num] = item.link;
    }

    // Sort ascending
    return Object.entries(unique)
        .sort((a, b) => parseInt(a[0]) - parseInt(b[0]))
        .map(([num, link]) => [`${num}p`, link]);
}

// --- NETLIFY HANDLER ---
exports.handler = async (event, context) => {
    try {
        // Handle GET query parameters
        const url = event.queryStringParameters.url;

        if (!url) {
            return {
                statusCode: 400,
                headers: { "Access-Control-Allow-Origin": "*" },
                body: JSON.stringify({ error: "Please provide a 'url' parameter. Example: ?url=YOUR_LINK" })
            };
        }

        if (!isEpornerUrl(url)) {
            return {
                statusCode: 400,
                headers: { "Access-Control-Allow-Origin": "*" },
                body: JSON.stringify({ error: "Only Eporner links allowed" })
            };
        }

        let data = await extractEporner(url);

        const allQualities = getAllQualities(data.qualities);
        const finalQualities = {};
        for (const [q, link] of allQualities) {
            finalQualities[q] = link;
        }

        return {
            statusCode: 200,
            headers: {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*" // CORS allow kiya gaya hai
            },
            body: JSON.stringify({
                success: Object.keys(finalQualities).length > 0,
                title: data.title,
                thumbnail: data.thumbnail,
                qualities: finalQualities
            })
        };

    } catch (error) {
        return {
            statusCode: 500,
            headers: { "Access-Control-Allow-Origin": "*" },
            body: JSON.stringify({ error: error.message })
        };
    }
};
