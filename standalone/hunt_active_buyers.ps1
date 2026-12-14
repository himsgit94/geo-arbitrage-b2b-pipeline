param(
    [int]$TopN = 12
)

$ErrorActionPreference = 'Stop'
$utf8 = [System.Text.UTF8Encoding]::new($false)
$outDir = 'd:\AI STUFF\testproject\outputs\navlabs-active-buyers'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

$keywords = @(
    'website', 'web design', 'redesign', 'landing page', 'shopify', 'webflow', 'wordpress',
    'automation', 'automate', 'scraper', 'scraping', 'dashboard', 'portal', 'calculator',
    'python', 'n8n', 'zapier', 'make.com', 'ai workflow', 'ai agent', 'crm', 'frontend',
    'ui/ux', 'web developer', 'contract', 'freelance', 'part-time', 'part_time'
)
$excludeTitle = '(?i)\b(staff|principal|director|vp|vice president|head of|engineering manager|field cto|solutions architect|plm analyst|devops|security engineer|customer service|support rep|sales rep)\b'

$results = @()
$seen = @{}
$headers = @{ 'User-Agent' = 'NavlabsActiveBuyerRadar/1.0' }

# 1. Remotive API (Design + Software Dev + Marketing — prioritizing contract/freelance)
$remotiveUrls = @(
    'https://remotive.com/api/remote-jobs?category=design&limit=30',
    'https://remotive.com/api/remote-jobs?category=software-dev&limit=40'
)
foreach ($rUrl in $remotiveUrls) {
    try {
        $remotive = Invoke-RestMethod -Uri $rUrl -Headers $headers -TimeoutSec 15
        foreach ($job in $remotive.jobs) {
            $title = [string]$job.title
            if ($title -match $excludeTitle) { continue }
            $company = [string]$job.company_name
            $jtype = [string]$job.job_type
            $url = [string]$job.url
            if ($seen.ContainsKey($url)) { continue }

            $salary = if ($job.salary) { [string]$job.salary } else { 'See listing' }
            $loc = if ($job.candidate_required_location) { [string]$job.candidate_required_location } else { 'Remote' }
            $pubDate = [datetime]::Parse([string]$job.publication_date).ToUniversalTime()
            $hoursAgo = [math]::Round(((Get-Date).ToUniversalTime() - $pubDate).TotalHours, 1)

            $descPlain = [System.Net.WebUtility]::HtmlDecode(([string]$job.description -replace '<[^>]+>', ' '))
            $descPlain = ($descPlain -replace '\s+', ' ').Trim()
            $blob = "$title $company $jtype $($job.category) $descPlain".ToLower()
            $matched = @($keywords | Where-Object { $blob.Contains($_) })
            if ($matched.Count -eq 0) { continue }
            $seen[$url] = $true

            $score = ($matched.Count * 8)
            if ($jtype -match '(?i)contract|freelance|part_time') { $score += 45 }
            if ($title -match '(?i)web|design|automation|shopify|webflow|wordpress|frontend|ui/ux|ai|python|landing') { $score += 25 }
            if ($hoursAgo -le 120) { $score += 15 }

            $snippet = if ($descPlain.Length -gt 220) { $descPlain.Substring(0, 220) + '...' } else { $descPlain }
            $results += [ordered]@{
                source = 'Remotive'
                company = $company
                title = "$title ($jtype)"
                location = $loc
                url = $url
                hours_ago = $hoursAgo
                budget_hint = $salary
                matched_skills = @($matched | Select-Object -First 6)
                score = $score
                snippet = $snippet
                suggested_pitch = "Hi $company team, saw your open $title listing on Remotive. At Navlabs, we work with US/UK/EU companies as a nimble design and automation partner (modern websites, custom tools, and AI/Python workflows delivered in fast 2-week sprints at a fraction of a local full-time hire). Happy to share relevant live builds and a quick scope if you are open to a contract studio partner. - Monika, Navlabs"
            }
        }
    } catch {
        Write-Output "WARN Remotive ($rUrl): $($_.Exception.Message)"
    }
}

# 2. WeWorkRemotely RSS (Design + Contract/Dev)
$wwrFeeds = @(
    @{ name='WWR Design'; url='https://weworkremotely.com/categories/remote-design-jobs.rss' },
    @{ name='WWR Dev'; url='https://weworkremotely.com/categories/remote-programming-jobs.rss' }
)
foreach ($feed in $wwrFeeds) {
    try {
        $resp = Invoke-WebRequest -Uri $feed.url -Headers $headers -TimeoutSec 15 -UseBasicParsing
        [xml]$xml = $resp.Content
        $items = $xml.rss.channel.item | Select-Object -First 35
        foreach ($it in $items) {
            $rawTitle = [string]$it.title
            $parts = $rawTitle -split ':\s*', 2
            $company = if ($parts.Count -eq 2) { $parts[0].Trim() } else { 'Hiring Company' }
            $title = if ($parts.Count -eq 2) { $parts[1].Trim() } else { $rawTitle.Trim() }
            if ($title -match $excludeTitle) { continue }
            $url = [string]$it.link
            if ($seen.ContainsKey($url)) { continue }

            $pubDate = [datetime]::Parse([string]$it.pubDate).ToUniversalTime()
            $hoursAgo = [math]::Round(((Get-Date).ToUniversalTime() - $pubDate).TotalHours, 1)
            $descPlain = [System.Net.WebUtility]::HtmlDecode(([string]$it.description -replace '<[^>]+>', ' '))
            $descPlain = ($descPlain -replace '\s+', ' ').Trim()
            $blob = "$title $company $descPlain".ToLower()
            $matched = @($keywords | Where-Object { $blob.Contains($_) })
            if ($matched.Count -eq 0) { continue }
            $seen[$url] = $true

            $score = ($matched.Count * 8)
            if ($blob -match 'contract|freelance|part-time|project') { $score += 40 }
            if ($title -match '(?i)web|design|automation|shopify|webflow|wordpress|frontend|ui/ux|ai|python') { $score += 25 }
            if ($hoursAgo -le 120) { $score += 15 }

            $snippet = if ($descPlain.Length -gt 220) { $descPlain.Substring(0, 220) + '...' } else { $descPlain }
            $results += [ordered]@{
                source = $feed.name
                company = $company
                title = $title
                location = 'Remote (US/UK/Global)'
                url = $url
                hours_ago = $hoursAgo
                budget_hint = 'See listing'
                matched_skills = @($matched | Select-Object -First 6)
                score = $score
                snippet = $snippet
                suggested_pitch = "Hi $company team, noticed your $title listing on WeWorkRemotely. At Navlabs we help US/UK/EU teams ship clean websites, interactive tools, and workflow automations on fast fixed-scope sprints. Happy to send over live examples and a quick delivery plan if you are open to a nimble contract studio. - Monika, Navlabs"
            }
        }
    } catch {
        Write-Output "WARN $($feed.name): $($_.Exception.Message)"
    }
}

# 3. Hacker News Algolia (Recent Startup Founder Freelance/Contract Posts)
try {
    $hnUrl = 'https://hn.algolia.com/api/v1/search_by_date?query=freelance+OR+contract+website+OR+automation+OR+design&tags=comment&hitsPerPage=15'
    $hn = Invoke-RestMethod -Uri $hnUrl -Headers $headers -TimeoutSec 15
    foreach ($hit in $hn.hits) {
        $text = [System.Net.WebUtility]::HtmlDecode(([string]$hit.comment_text -replace '<[^>]+>', ' '))
        $text = ($text -replace '\s+', ' ').Trim()
        if ($text.Length -lt 60) { continue }
        $url = "https://news.ycombinator.com/item?id=$($hit.objectID)"
        if ($seen.ContainsKey($url)) { continue }
        $seen[$url] = $true

        $createdUtc = [datetime]::Parse([string]$hit.created_at).ToUniversalTime()
        $hoursAgo = [math]::Round(((Get-Date).ToUniversalTime() - $createdUtc).TotalHours, 1)
        if ($hoursAgo -gt 720) { continue }
        $blob = $text.ToLower()
        $matched = @($keywords | Where-Object { $blob.Contains($_) })
        if ($matched.Count -eq 0) { continue }

        $emailHint = ''
        if ($text -match '([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})') { $emailHint = $matches[1] }
        $snippet = if ($text.Length -gt 220) { $text.Substring(0, 220) + '...' } else { $text }

        $results += [ordered]@{
            source = 'Hacker News'
            company = "HN: $($hit.author)"
            title = if ($emailHint) { "Founder post ($emailHint)" } else { "Founder post by $($hit.author)" }
            location = 'Remote / Startup'
            url = $url
            hours_ago = $hoursAgo
            budget_hint = if ($emailHint) { $emailHint } else { 'See HN post' }
            matched_skills = @($matched | Select-Object -First 6)
            score = ($matched.Count * 10) + $(if ($emailHint) { 30 } else { 0 }) + $(if ($hoursAgo -le 168) { 15 } else { 0 })
            snippet = $snippet
            suggested_pitch = "Hi $($hit.author), saw your Hacker News post. At Navlabs we ship studio-grade websites, internal tools, and Python/AI workflow automations for startups on fast fixed-scope sprints. Happy to share live builds and a quick scope if you are still looking. - Monika, Navlabs"
        }
    }
} catch {
    Write-Output "WARN HN: $($_.Exception.Message)"
}

$top = @($results | Sort-Object -Property @{Expression={$_['score']}; Descending=$true}, @{Expression={$_['hours_ago']}; Ascending=$true} | Select-Object -First $TopN)

$payload = [ordered]@{
    updated_at = (Get-Date).ToString('yyyy-MM-dd HH:mm IST')
    sources = @('Remotive API (Design & Dev)', 'WeWorkRemotely RSS', 'Hacker News Algolia')
    total_scanned = $results.Count
    buyers = $top
}

$json = $payload | ConvertTo-Json -Depth 10
[System.IO.File]::WriteAllText("$outDir\buyers.json", $json, $utf8)
[System.IO.File]::WriteAllText("$outDir\buyers_data.js", "window.NAVLABS_BUYERS = $json;`n", $utf8)
Write-Output "SCANNED_MATCHES=$($results.Count) SAVED_TOP=$($top.Count)"
foreach ($b in $top | Select-Object -First 8) {
    Write-Output "[$($b.source) | score=$($b.score) | $($b.hours_ago)h ago | $($b.budget_hint)] $($b.company) - $($b.title)"
}
