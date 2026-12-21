# ADR 0019: Image thumbnails and previews

* Status: accepted (2026-12-21)
* Date: 2026-12-21

## Context

Django's admin never shows images. A change list shows an `ImageField` as a file
path, and only if the developer lists it in `list_display`. A change form shows
"Currently: products/photo.jpg" and a file input. Developers who want
thumbnails write a `list_display` method returning an `<img>`, admin by admin.
Shops, catalogues and galleries are common Django admins, so this is a gap a
zero-config admin should close.

Kora's rules shape the answer: no runtime dependency besides Django, never
override a customisation, a strict CSP, and nothing a user may not see.

## Decision

* **Which image.** The model's first `ImageField`, in declaration order.
  `ModelAdmin.kora_image_field` names another one, or `None` for none. A name
  that is not an `ImageField` of the model falls back to the first one and
  raises the system check `kora.E005`. `FileField`s are ignored, even when they
  hold images: guessing from file extensions would be unreliable.
* **No resizing.** Resizing needs Pillow or a service, and a place to store the
  results. Kora shows the stored file, small: 40 × 40 pixels in lists with
  `loading="lazy"` and `decoding="async"`, so only the visible rows download
  their image. Projects that already have smaller versions (easy-thumbnails,
  sorl-thumbnail, a CDN resizer) return their URL from an optional
  `ModelAdmin.kora_image_url(obj)`.
* **Change lists** (feature `image_thumbnails`). Only when `list_display` is
  Django's default or Kora's (`smart_list_display`). The thumbnail is the first
  column, a method of the generated admin named `kora_thumbnail`, headed with
  the field's verbose name (kept lazy, so translated per request). With the
  default links it links to the object together with the next column, the
  name: a thumbnail alone would leave the name as plain text. Not sortable.
  CSV and Excel exports write the image's path in its place.
* **Change forms** (feature `image_preview`). A field whose widget is exactly
  Django's `AdminFileWidget` gets `KoraImageInput`, a subclass whose template is
  a preview followed by an `{% include %}` of Django's own template. Django's
  markup therefore stays right on every supported version. Any other widget
  (`formfield_overrides`, an explicit `widget`) is kept, and so is a customised
  `formfield_for_dbfield`. Inlines with images are wrapped as for
  `inline_fk_autocomplete` (ADR 0006). The wrapping helper now lets features
  wrap an inline another feature already wrapped. Before, the order of features
  decided which one won.
* **Preview before saving.** `image-input.js` shows a chosen file through an
  object URL: the file stays in the browser. A CSP without `img-src blob:` only
  hides that preview. Event delegation covers inline rows added later. An image
  that fails to load is hidden rather than shown broken.
* **Quick look.** The panel shows the image above the fields, but only when the
  change form shows the image field (or the admin gives `kora_image_url`). An
  admin that hides the field from its form does not expose it here either.
* **Safety.** URLs must be relative or `http(s)`. `javascript:`, `data:` and
  others are dropped with a warning in the `kora` logger. URLs are escaped by
  `format_html` on the server and set as a property in the browser, never as
  HTML. Sizes come from `width`/`height` attributes and classes, never inline
  styles. A storage error is logged and the object is shown without its image.
  Every view keeps its permission checks: the image is read only after them.

## Consequences

* Shops and catalogues get thumbnails and previews with no code. The admin
  classes stay as they are.
* A list of 100 rows may download 100 full-size images, lazily. Projects with
  heavy images should give `kora_image_url` a resized version.
* A `list_display` that names the image field still shows its path. Turning
  it into a thumbnail would change the developer's own columns.
* Read-only users see Django's link to the file on the change page, and the
  image in the quick look.
* Pillow joins the test dependencies (Django's `ImageField` needs it), never
  Kora's.
