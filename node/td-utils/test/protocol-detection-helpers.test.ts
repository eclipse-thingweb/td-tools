/*
 *  Copyright (c) 2026 Contributors to the Eclipse Foundation
 *
 *  See the NOTICE file(s) distributed with this work for additional
 *  information regarding copyright ownership.
 *
 *  This program and the accompanying materials are made available under the
 *  terms of the Eclipse Public License v. 2.0 which is available at
 *  http://www.eclipse.org/legal/epl-2.0, or the W3C Software Notice and
 *  Document License (2015-05-13) which is available at
 *  https://www.w3.org/Consortium/Legal/2015/copyright-software-and-document.
 *
 *  SPDX-License-Identifier: EPL-2.0 OR W3C-20150513
 */
import {
    addProtocolScheme,
    detectProtocolInAffordance,
    detectProtocolInForms,
    detectProtocolSchemes,
    getHrefInfo,
    ProtocolSchemeMap,
} from "../index";

describe("getHrefInfo", () => {
    it("should return the protocol and the uri of an href", () => {
        expect(getHrefInfo("http://mylamp.example.com:8080/properties/status")).toEqual({
            protocol: "http",
            uri: "http://mylamp.example.com:8080",
        });
    });

    it("should return undefined without an href", () => {
        expect(getHrefInfo(undefined)).toBeUndefined();
        expect(getHrefInfo("")).toBeUndefined();
    });
});

describe("addProtocolScheme", () => {
    it("should add a new protocol and a new scheme of a known protocol", () => {
        const schemes: ProtocolSchemeMap = {};

        addProtocolScheme(schemes, { protocol: "http", uri: "http://a.example.com" });
        addProtocolScheme(schemes, { protocol: "http", uri: "http://b.example.com" }, "longpoll");

        expect(schemes).toEqual({
            http: [{ uri: "http://a.example.com" }, { uri: "http://b.example.com", subprotocol: "longpoll" }],
        });
    });

    it("should not add the same scheme twice", () => {
        const schemes: ProtocolSchemeMap = {};

        addProtocolScheme(schemes, { protocol: "mqtt", uri: "mqtt://a.example.com" }, "sparkplug");
        addProtocolScheme(schemes, { protocol: "mqtt", uri: "mqtt://a.example.com" }, "sparkplug");

        expect(schemes.mqtt).toHaveLength(1);
    });

    it("should add the same uri again when the subprotocol is different", () => {
        const schemes: ProtocolSchemeMap = {};

        addProtocolScheme(schemes, { protocol: "http", uri: "http://a.example.com" });
        addProtocolScheme(schemes, { protocol: "http", uri: "http://a.example.com" }, "longpoll");
        addProtocolScheme(schemes, { protocol: "http", uri: "http://a.example.com" }, "sse");

        expect(schemes.http).toEqual([
            { uri: "http://a.example.com" },
            { uri: "http://a.example.com", subprotocol: "longpoll" },
            { uri: "http://a.example.com", subprotocol: "sse" },
        ]);
    });

    it("should ignore a missing href info", () => {
        const schemes: ProtocolSchemeMap = {};

        addProtocolScheme(schemes, undefined);

        expect(schemes).toEqual({});
    });
});

describe("detectProtocolInForms", () => {
    it("should add the schemes of the forms, with their subprotocol", () => {
        const schemes: ProtocolSchemeMap = {};

        detectProtocolInForms(schemes, [
            { href: "http://mylamp.example.com:1234/status" },
            { href: "http://mylamp.example.com:1235/status", subprotocol: "longpoll" },
            { href: "mqtt://mylamp.example.com/status" },
        ]);

        expect(schemes).toEqual({
            http: [
                { uri: "http://mylamp.example.com:1234" },
                { uri: "http://mylamp.example.com:1235", subprotocol: "longpoll" },
            ],
            mqtt: [{ uri: "mqtt://mylamp.example.com" }],
        });
    });

    it("should do nothing without forms", () => {
        const schemes: ProtocolSchemeMap = {};

        detectProtocolInForms(schemes, undefined);

        expect(schemes).toEqual({});
    });
});

describe("detectProtocolInAffordance", () => {
    it("should add the schemes of the forms of every affordance", () => {
        const schemes: ProtocolSchemeMap = {};

        detectProtocolInAffordance(schemes, {
            status: { forms: [{ href: "https://mylamp.example.com/status" }] },
            toggle: { forms: [{ href: "coap://mylamp.example.com/toggle" }] },
        });

        expect(schemes).toEqual({
            https: [{ uri: "https://mylamp.example.com" }],
            coap: [{ uri: "coap://mylamp.example.com" }],
        });
    });

    it("should do nothing without an affordance", () => {
        const schemes: ProtocolSchemeMap = {};

        detectProtocolInAffordance(schemes, undefined);

        expect(schemes).toEqual({});
    });
});

describe("package entry point", () => {
    it("should still detect the schemes of a whole TD", () => {
        const td = { base: "http://mylamp.example.com", forms: [{ href: "mqtt://mylamp.example.com/all" }] };

        expect(detectProtocolSchemes(JSON.stringify(td))).toEqual({
            http: [{ uri: "http://mylamp.example.com" }],
            mqtt: [{ uri: "mqtt://mylamp.example.com" }],
        });
    });
});
