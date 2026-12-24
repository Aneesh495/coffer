"""
ISO 20022 XML message parsing, serialization, and schema validation helpers.
"""

import xml.etree.ElementTree as ET
from typing import Dict, Any, Optional


class Iso20022Helper:
    """
    Utilities for ISO 20022 XML document serialization, inspection,
    and extraction of core payment attributes.
    """

    @staticmethod
    def parse_pacs008(xml_content: str) -> Dict[str, Any]:
        """
        Parses a single-transaction pacs.008.001.10 credit transfer XML payload.
        """
        root = ET.fromstring(xml_content)
        records = [element for element in root.iter()
                   if element.tag.rsplit("}", 1)[-1] == "CdtTrfTxInf"]
        if len(records) != 1:
            raise ValueError("pacs.008 parser requires exactly one transaction")
        transaction = records[0]
        # Handle namespaces if present
        def find_element(elem: ET.Element, tag: str) -> Optional[ET.Element]:
            for child in elem.iter():
                if child.tag.rsplit("}", 1)[-1] == tag:
                    return child
            return None

        def get_text(elem: Optional[ET.Element]) -> str:
            if elem is None:
                return ""
            if elem.text and elem.text.strip():
                return elem.text.strip()
            for sub in elem.iter():
                if sub is not elem and sub.text and sub.text.strip():
                    return sub.text.strip()
            return ""

        msg_id = get_text(find_element(root, "MsgId"))
        instructing_agent = get_text(find_element(root, "InstgAgt"))
        tx_id = get_text(find_element(transaction, "TxId"))
        end_to_end_id = get_text(find_element(transaction, "EndToEndId"))
        instd_amt = get_text(find_element(transaction, "InstdAmt"))
        debtor_name = get_text(find_element(transaction, "Dbtr"))
        debtor_acct = get_text(find_element(transaction, "DbtrAcct"))
        debtor_bic = get_text(find_element(transaction, "DbtrAgt"))
        creditor_name = get_text(find_element(transaction, "Cdtr"))
        creditor_bic = get_text(find_element(transaction, "CdtrAgt"))

        return {
            "message_id": msg_id,
            "instructing_agent": instructing_agent,
            "transaction_id": tx_id,
            "end_to_end_id": end_to_end_id,
            "instructed_amount": instd_amt,
            "debtor_name": debtor_name,
            "debtor_account": debtor_acct,
            "debtor_bic": debtor_bic,
            "creditor_name": creditor_name,
            "creditor_bic": creditor_bic,
        }

    @staticmethod
    def parse_pacs002(xml_content: str) -> Dict[str, Any]:
        """
        Parses a single-transaction pacs.002.001.12 payment status report XML payload.
        """
        root = ET.fromstring(xml_content)
        records = [element for element in root.iter()
                   if element.tag.rsplit("}", 1)[-1] == "TxInfAndSts"]
        if len(records) != 1:
            raise ValueError("pacs.002 parser requires exactly one transaction")
        transaction = records[0]
        def find_element(elem: ET.Element, tag: str) -> Optional[ET.Element]:
            for child in elem.iter():
                if child.tag.rsplit("}", 1)[-1] == tag:
                    return child
            return None

        def get_text(elem: Optional[ET.Element]) -> str:
            if elem is None:
                return ""
            if elem.text and elem.text.strip():
                return elem.text.strip()
            for sub in elem.iter():
                if sub is not elem and sub.text and sub.text.strip():
                    return sub.text.strip()
            return ""

        msg_id = get_text(find_element(root, "MsgId"))
        orig_msg_id = get_text(find_element(transaction, "OrgnlMsgId"))
        if not orig_msg_id:
            original_group = find_element(root, "OrgnlGrpInfAndSts")
            if original_group is not None:
                orig_msg_id = get_text(find_element(original_group, "OrgnlMsgId"))
        orig_tx_id = get_text(find_element(transaction, "OrgnlTxId"))
        status = get_text(find_element(transaction, "TxSts"))
        reason_code = get_text(find_element(transaction, "Cd"))
        addtl_info = get_text(find_element(transaction, "AddtlInf"))

        return {
            "message_id": msg_id,
            "original_message_id": orig_msg_id,
            "original_transaction_id": orig_tx_id,
            "transaction_status": status,
            "reason_code": reason_code,
            "additional_info": addtl_info
        }

    @staticmethod
    def validate_pacs008_structure(xml_content: str) -> bool:
        """
        Validates basic structure of pacs.008 message.
        """
        try:
            root = ET.fromstring(xml_content)
            # This is a basic hierarchy check, not ISO XSD validation.
            def local_name(elem):
                return elem.tag.rsplit("}", 1)[-1]
            if local_name(root) != "Document":
                return False
            for transfer in root:
                if local_name(transfer) == "FIToFICstmrCdtTrf":
                    child_names = {local_name(child) for child in transfer}
                    if {"GrpHdr", "CdtTrfTxInf"} <= child_names:
                        return True
            return False
        except ET.ParseError:
            return False
