# Eclipse Thingweb - TD Utils

[![TD Utils CI Pipeline](https://github.com/eclipse-thingweb/td-tools/actions/workflows/ci-td-utils.yaml/badge.svg)](https://github.com/eclipse-thingweb/td-tools/actions/workflows/ci-td-utils.yaml)
[![CodeQL](https://github.com/eclipse-thingweb/td-tools/actions/workflows/codeql-analysis.yml/badge.svg)](https://github.com/eclipse-thingweb/td-tools/actions/workflows/codeql-analysis.yml)
[![ESLint](https://github.com/eclipse-thingweb/td-tools/actions/workflows/eslint.yml/badge.svg)](https://github.com/eclipse-thingweb/td-tools/actions/workflows/eslint.yml)
[![Prettier](https://github.com/eclipse-thingweb/td-tools/actions/workflows/prettier.yml/badge.svg)](https://github.com/eclipse-thingweb/td-tools/actions/workflows/prettier.yml)

The package provides utility tools for TDs, such as:

-   Detecting protocol schemes in a TD
-   Using the building blocks of the protocol detection on their own

## Usage

-   Install this package via NPM (`npm install @thingweb/td-utils`) (or clone the repo, change to `node/td-utils` and install the package with `npm install`)
-   Node.js or Browser import:

    -   Node.js: Require the package and use the functions

```javascript
const tdUtils = require("@thingweb/td-utils");
```

-   Browser: Import the `tdUtils` object as a global by adding a script tag to your HTML.

```html
<script src="./node_modules/@thingweb/td-utils/dist/web-bundle.min.js"></script>
```

## Protocol detection

`detectProtocolSchemes(td)` takes a TD as a string and returns the protocol schemes that it uses, grouped by protocol:

```javascript
const { detectProtocolSchemes } = require("@thingweb/td-utils");

detectProtocolSchemes(JSON.stringify(td));
// { http: [{ uri: "http://mylamp.example.com:1234" }], mqtt: [{ uri: "mqtt://mylamp.example.com:1234" }] }
```

The functions that it is built from are exported as well, for use cases that only need a part of the detection. All of them add their results to the protocol scheme map that is passed in (an object that maps a protocol to a list of `{ uri, subprotocol? }`) and skip schemes that are already there.

| Function                                                     | Description                                                                                                                                             |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `getHrefInfo(href)`                                          | Returns `{ protocol, uri }` for an href, where `uri` is the scheme and host (e.g. `http://mylamp.example.com:8080`), or `undefined` if there is no href |
| `addProtocolScheme(protocolSchemes, hrefInfo, subprotocol?)` | Adds the scheme of an href info to the map                                                                                                              |
| `detectProtocolInForms(protocolSchemes, forms)`              | Adds the schemes of the `href`s (and `subprotocol`s) of a list of forms, e.g. `td.forms`                                                                |
| `detectProtocolInAffordance(protocolSchemes, affordance)`    | Adds the schemes of the forms of every property, action or event of `td.properties`, `td.actions` or `td.events`                                        |

```javascript
const { detectProtocolInForms, detectProtocolInAffordance } = require("@thingweb/td-utils");

const protocolSchemes = {};

detectProtocolInForms(protocolSchemes, td.forms);
detectProtocolInAffordance(protocolSchemes, td.properties);
```

## License

Licensed under the Eclipse or W3C license, see [License](https://github.com/eclipse-thingweb/td-tools/blob/main/LICENSE.md).
