MyDapytains
===========

[![Flask Server Tests](https://github.com/distributed-text-services/MyDapytains/actions/workflows/dts-validator.yml/badge.svg)](https://github.com/distributed-text-services/MyDapytains/actions/workflows/dts-validator.yml) [![Test](https://github.com/distributed-text-services/MyDapytains/actions/workflows/test.yml/badge.svg)](https://github.com/distributed-text-services/MyDapytains/actions/workflows/test.yml)

*The name of the library is completely temporary*.

This library offers a base python implementation of the following functionalities:

- Parsing of machine-actionable citeStructure and citeData to retrieve reference, structure and citable unit metadata within a TEI file 
- Reuse of citeStructure architecture to retrieve and build partial documents, based on provided reference.
- Support for multiple citeStructure, similar to the ?tree parameter of the DTS Specifications.

This library will:

- Provide a base implementation of the DTS API, using python as a server-side language
- Provide some light "caching" features, to avoid reparsing document at query time.

## ToDo

- Support XSL transformation with mediaType dictionary for outputting different data
- Add tests to webapp


## WebApp

You can try the webapp with `make start`, or with:

```shell
python -m dapytains.app.init_db  # (re)creates the database and ingests the catalog
python -m dapytains.app.wsgi     # or: gunicorn --workers 4 --threads 4 dapytains.app.wsgi:app
```

It uses test files at the moment.

## Guidelines

### Document level guidelines

1. For TEI document to be accessible in full, no specific requirements are necessary.
2. For TEI document to have a single citation tree, they must provide at least one element 
   at the XPath `/TEI/teiHeader/encodingDesc/refsDecl[@default='true']/citeStructure`.
3. For TEI document to have multiple citation trees, they must provide at least one element 
   at the XPath `/TEI/teiHeader/encodingDesc/refsDecl[@default='true']/citeStructure` and any number of element matching
   the XPath `/TEI/teiHeader/encodingDesc/refsDecl[@n]/citeStructure`, where `@n` holds the citation tree name.

4. Milestone elements (`<pb/>`, `<cb/>`, `<lb/>`, `<milestone/>`) must be declared explicitly by wrapping their step in
   `dap:self-closing()`, at every level including the innermost one:
   `match="//body//dap:self-closing(cb[@type='main'])"`. A `match` whose last step is one of these elements and is not
   wrapped is rejected with a `ValueError` when the citation tree is parsed: nothing is guessed. The marker is parsed
   out and never evaluated as XPath (no namespace declaration needed).

   ```xml
   <citeStructure unit="page" match="//body//dap:self-closing(pb)" use="@n">
     <citeStructure unit="column" match=".//dap:self-closing(cb)" use="@n" delim=".">
       <citeStructure unit="line" match="dap:self-closing(lb)" use="@n" delim="."/>
     </citeStructure>
   </citeStructure>
   ```

   A passage for a milestone unit runs from that milestone up to, but excluding, the next one in document order: the
   next `lb`, or the next `cb`/`pb` if it comes first. This holds wherever the milestones sit in the tree
   (`<lb n="1"/><p>abc<lb n="2"/>def</p>`: the passage for line 1 is `<lb n="1"/><p>abc</p>`). Passages of nested
   units also carry the milestones giving them their identity (the `cb`, the `pb`).

   Units nested in a milestone may be written bare (`dap:self-closing(lb)`) or with the explicit `.//` prefix
   (`.//dap:self-closing(lb)`): both are equivalent, since a bare step is read as `.//step` (nested units are
   siblings located document-wide, not children). Anything starting with `.`, `/`, `(` or an axis is left untouched.

   Rules: wrap only the step (with its own filters, e.g. `dap:self-closing(cb[@type='main'])`), not the whole path;
   one marker per `match`. Malformed markers (unbalanced, empty, duplicated) raise a `ValueError` too.

   **Migration (since 1.0.0rc5):** earlier versions guessed milestones (first match has no child nodes). That guess
   is removed: add the marker to every `citeStructure` selecting `pb`, `cb`, `lb` or `milestone`, nested or innermost. Unmarked ones now fail at parsing time.

We are currently figuring out the Resource level metadata.

See one of our test files to check out the minimal requirements: we have one 
[with citeData](./tests/tei/test_citeData_two_levels.xml) and one [with multiple trees](./tests/tei/multiple_tree.xml)

### Collection and Resource level guidelines

Collection and Resource level guidelines can be provided through file named dts-metadata.xml in each subfolder of a 
given repository. We are currently looking at using external file that would help you ingest metadata, while leaving you
the option to load up metadata yourself.

The current schema for the collection catalog ingestion is available in [./tests/catalog/schema.rng](./tests/catalog/schema.rng).


## Support

Funded via the CLLG Project.

Ce travail a bénéficié d’une aide de l’État gérée par l’Agence Nationale de la
Recherche au titre de France 2030 portant la référence « ANR-24-RRII- 0002 » et opéré par
le Programme Inria Quadrant.