source "https://rubygems.org"

gem "jekyll", "~> 4.3"
gem "webrick"            # required by `jekyll serve` on Ruby 3+

group :jekyll_plugins do
  gem "jekyll-feed"
  gem "jekyll-seo-tag"
  gem "jekyll-sitemap"
  gem "jekyll-redirect-from"
  gem "jekyll-scholar"   # renders _bibliography/papers.bib on /papers/
end

group :test do
  gem "html-proofer"
end
