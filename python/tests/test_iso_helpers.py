"""
Unit test suite for ISO 20022 XML parsing and validation helpers.
"""

import unittest
from coffer_sdk.iso_helpers import Iso20022Helper


SAMPLE_PACS008 = """<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.008.001.10">
    <FIToFICstmrCdtTrf>
        <GrpHdr>
            <MsgId>MSG-2026-0001</MsgId>
            <CreDtTm>2026-11-02T12:00:00Z</CreDtTm>
            <NbOfTxs>1</NbOfTxs>
            <InstgAgt><FinInstnId><BICFI>CHASUS33XXX</BICFI></FinInstnId></InstgAgt>
            <InstdAgt><FinInstnId><BICFI>BOFAUS3NXXX</BICFI></FinInstnId></InstdAgt>
        </GrpHdr>
        <CdtTrfTxInf>
            <PmtId>
                <EndToEndId>E2E-9999</EndToEndId>
                <TxId>TX-8888</TxId>
            </PmtId>
            <IntrBkSttlmAmt Ccy="USD">50000.00</IntrBkSttlmAmt>
            <InstdAmt Ccy="USD">50000.00</InstdAmt>
            <Dbtr><Nm>Acme Global Inc</Nm></Dbtr>
            <DbtrAcct><Id><Othr><Id>ACT-100</Id></Othr></Id></DbtrAcct>
            <DbtrAgt><FinInstnId><BICFI>CHASUS33XXX</BICFI></FinInstnId></DbtrAgt>
            <Cdtr><Nm>Starlight Retail LLC</Nm></Cdtr>
            <CdtrAcct><Id><Othr><Id>ACT-200</Id></Othr></Id></CdtrAcct>
            <CdtrAgt><FinInstnId><BICFI>BOFAUS3NXXX</BICFI></FinInstnId></CdtrAgt>
        </CdtTrfTxInf>
    </FIToFICstmrCdtTrf>
</Document>"""

SAMPLE_PACS002 = """<?xml version="1.0" encoding="UTF-8"?>
<Document xmlns="urn:iso:std:iso:20022:tech:xsd:pacs.002.001.12">
    <FIToFIPmtStsRpt>
        <GrpHdr>
            <MsgId>MSG-STAT-001</MsgId>
            <CreDtTm>2026-11-02T12:01:00Z</CreDtTm>
        </GrpHdr>
        <TxInfAndSts>
            <OrgnlMsgId>MSG-2026-0001</OrgnlMsgId>
            <OrgnlTxId>TX-8888</OrgnlTxId>
            <TxSts>ACCP</TxSts>
            <StsRsnInf>
                <Rsn><Cd>ACTC</Cd></Rsn>
                <AddtlInf>Accepted technical validation</AddtlInf>
            </StsRsnInf>
        </TxInfAndSts>
    </FIToFIPmtStsRpt>
</Document>"""


class TestIso20022Helper(unittest.TestCase):

    def test_parse_pacs008(self):
        res = Iso20022Helper.parse_pacs008(SAMPLE_PACS008)
        self.assertEqual(res["message_id"], "MSG-2026-0001")
        self.assertEqual(res["transaction_id"], "TX-8888")
        self.assertEqual(res["end_to_end_id"], "E2E-9999")
        self.assertEqual(res["instructed_amount"], "50000.00")
        self.assertEqual(res["debtor_name"], "Acme Global Inc")
        self.assertEqual(res["debtor_account"], "ACT-100")
        self.assertEqual(res["creditor_name"], "Starlight Retail LLC")

    def test_validate_pacs008_structure(self):
        self.assertTrue(Iso20022Helper.validate_pacs008_structure(SAMPLE_PACS008))
        invalid_xml = "<Document><UnknownRoot /></Document>"
        self.assertFalse(Iso20022Helper.validate_pacs008_structure(invalid_xml))

    def test_payment_fields_do_not_match_tag_suffixes(self):
        payload = SAMPLE_PACS008.replace("<MsgId>", "<OtherMsgId>WRONG</OtherMsgId><MsgId>")
        payload = payload.replace("<TxId>", "<OtherTxId>WRONG</OtherTxId><TxId>")
        parsed = Iso20022Helper.parse_pacs008(payload)
        self.assertEqual(parsed["message_id"], "MSG-2026-0001")
        self.assertEqual(parsed["transaction_id"], "TX-8888")
        report = SAMPLE_PACS002.replace("<MsgId>", "<OrgnlMsgId>WRONG</OrgnlMsgId><MsgId>")
        self.assertEqual(Iso20022Helper.parse_pacs002(report)["message_id"], "MSG-STAT-001")

    def test_structure_rejects_suffixes_and_unrelated_siblings(self):
        for payload in (
            "<Document><FakeFIToFICstmrCdtTrf><FakeGrpHdr/><FakeCdtTrfTxInf/></FakeFIToFICstmrCdtTrf></Document>",
            "<Document><FIToFICstmrCdtTrf/><GrpHdr/><CdtTrfTxInf/></Document>",
        ):
            self.assertFalse(Iso20022Helper.validate_pacs008_structure(payload))
        self.assertTrue(Iso20022Helper.validate_pacs008_structure(
            "<Document><FIToFICstmrCdtTrf><GrpHdr/><CdtTrfTxInf/></FIToFICstmrCdtTrf></Document>"))

    def test_single_transaction_parser_rejects_batch_or_missing_records(self):
        import copy
        import xml.etree.ElementTree as ET
        for parser, sample, tag in (
            (Iso20022Helper.parse_pacs008, SAMPLE_PACS008, "CdtTrfTxInf"),
            (Iso20022Helper.parse_pacs002, SAMPLE_PACS002, "TxInfAndSts"),
        ):
            doc = ET.fromstring(sample)
            parent = doc[0]
            tx = next(child for child in parent if child.tag.rsplit("}", 1)[-1] == tag)
            parent.append(copy.deepcopy(tx))
            with self.subTest(tag=tag, count=2), self.assertRaisesRegex(ValueError, "exactly one transaction"):
                parser(ET.tostring(doc, encoding="unicode"))
            parent.remove(parent[-1])
            parent.remove(tx)
            with self.subTest(tag=tag, count=0), self.assertRaisesRegex(ValueError, "exactly one transaction"):
                parser(ET.tostring(doc, encoding="unicode"))

    def test_pacs002_preserves_original_group_message_id(self):
        sample = SAMPLE_PACS002.replace("<OrgnlMsgId>MSG-2026-0001</OrgnlMsgId>", "")
        sample = sample.replace("<TxInfAndSts>", "<OrgnlGrpInfAndSts><OrgnlMsgId>MSG-2026-0001</OrgnlMsgId></OrgnlGrpInfAndSts><TxInfAndSts>")
        self.assertEqual(Iso20022Helper.parse_pacs002(sample)["original_message_id"], "MSG-2026-0001")

    def test_parse_pacs002(self):
        res = Iso20022Helper.parse_pacs002(SAMPLE_PACS002)
        self.assertEqual(res["message_id"], "MSG-STAT-001")
        self.assertEqual(res["original_message_id"], "MSG-2026-0001")
        self.assertEqual(res["original_transaction_id"], "TX-8888")
        self.assertEqual(res["transaction_status"], "ACCP")
        self.assertEqual(res["reason_code"], "ACTC")


if __name__ == "__main__":
    unittest.main()
