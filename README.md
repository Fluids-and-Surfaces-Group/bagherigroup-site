# bagherigroup.com

Website of the Fluids and Surfaces Group at KTH, built with [Jekyll](https://jekyllrb.com/) and
published by GitHub Pages. Every push to `main` rebuilds and publishes the site automatically
(see the **Actions** tab); changes are live after a minute or two.

## How to update the site

You can edit files directly on github.com (open the file → pencil icon → *Commit changes*).

| What | Where | How |
|---|---|---|
| News post | `_posts/` | Add a file `YYYY-MM-DD-short-title.md` (copy an existing post). Images go in `assets/images/`. |
| Publication | `_bibliography/papers.bib` | Paste the BibTeX entry (e.g. from the DOI) at the top. The newest article appears automatically in the right column. |
| Team member | `_data/team.yml` | Add or move an entry under `current:` or `alumni:`. Photos go in `assets/images/team/` (square, ~400 px). |
| Funders | `_data/funders.yml` | `current:` logos are shown at the bottom of every page; `previous:` on the Team page. |
| Research themes | `_data/research.yml` | Shown on the Research page and as cards on the homepage. Keep the text general. |
| Right-column boxes | `_includes/sidebar.html` | Project highlights (ERC, VR, Digital Futures & Hitachi). |
| Group photos | `_data/group_photos.yml` | Newest first; a small `thumb` and a `full` image. |
| Homepage carousel | `_data/carousel.yml` | Images and captions. |
| Menu | `_data/navigation.yml` | |
| Other pages | `_pages/`, `index.md` | Markdown or HTML. |

Before publishing photos, remove location/camera metadata and resize them (max ~2000 px).

## Preview locally (optional)

```sh
bundle install
bundle exec jekyll serve      # then open http://localhost:4000
```

`tools/` holds the one-off scripts used to migrate the old WordPress site (not part of the build).
