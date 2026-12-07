---
layout: page
title: Group photos
permalink: /group-photos/
---
{%- comment -%} Edit the list in _data/group_photos.yml {%- endcomment -%}
<ul class="photo-grid">
  {%- for ph in site.data.group_photos %}
  <li>
    <a href="{{ ph.full | relative_url }}"><img src="{{ ph.thumb | relative_url }}" alt="Group photo: {{ ph.caption }}" loading="lazy"></a>
    <span>{{ ph.caption }}</span>
  </li>
  {%- endfor %}
</ul>
