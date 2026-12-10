"""CST SendLIR/UpdateLIR attributes follow the assignment status only.

1 Unassigned: key fields only; 2 Internal: + serviceDescription; 3 Business: + organization, customerTypeId,
region/city, contact, dates; 4 Individual: + regionId (mandatory), accessTechnologyId."""
import unittest
from ipaddress import ip_network

import backend.main as app

CUSTOMER = {
    "organization_name": "Alpha", "organization_id": "1234567890", "customer_type_id": "2", "region_id": "14", "city_id": "1",
    "full_name": "Test Contact", "mobile_number": "966500000000", "id_number": "1000000000", "email": "a@example.com",
    "assignment_date": "2026-11-21", "service_description": "Firewall management", "access_technology_id": "1",
    "ownership_type": "BUSINESS",
}
CUSTOMER_KEYS = {"organizationId", "organizationName", "customerTypeId", "regionId", "cityId", "contact", "assignmentDate", "updateDate"}


def resource(status_id: int):
    base = app.cst_resource_from_network(ip_network("87.101.152.0/30"), "uuid-1", "assignment", "a-1", "a-1")
    return base.model_copy(update={**CUSTOMER, "assignment_status_id": status_id})


def record(status_id: int, operation: str = "SEND") -> dict:
    return app.cst_payload_for_resource(resource(status_id), operation, "tx-1", "c")["data"][0]


class CstPayloadByStatusTest(unittest.TestCase):
    def test_unassigned_sends_key_fields_only(self):
        self.assertEqual(set(record(1)), {"transactionId", "ipSubnet", "asn", "ipVersionId", "assignmentStatusId"}, "old owner data is not sent")
        self.assertEqual(set(record(1, "UPDATE")), {"transactionId", "assignmentStatusId"})

    def test_internal_sends_service_description_only(self):
        for operation in ("SEND", "UPDATE"):
            sent = record(2, operation)
            self.assertEqual(sent["serviceDescription"], "Firewall management")
            self.assertFalse((CUSTOMER_KEYS | {"accessTechnologyId"}) & set(sent), operation)

    def test_business_sends_customer_fields_without_internal_or_individual_ones(self):
        for operation in ("SEND", "UPDATE"):
            sent = record(3, operation)
            self.assertTrue(CUSTOMER_KEYS <= set(sent), operation)
            self.assertEqual(set(sent["contact"]), {"fullName", "mobileNumber", "idNumber", "email"})
            self.assertFalse({"serviceDescription", "accessTechnologyId"} & set(sent), operation)

    def test_individual_sends_region_and_access_technology_only(self):
        with_description = resource(4).model_copy(update={"description": "Home user"})
        self.assertEqual(set(record(4)), {"transactionId", "ipSubnet", "asn", "ipVersionId", "assignmentStatusId", "regionId", "accessTechnologyId"})
        update = app.cst_payload_for_resource(with_description, "UPDATE", "tx-1", "c")["data"][0]
        self.assertEqual(set(update), {"transactionId", "assignmentStatusId", "regionId", "accessTechnologyId"})
        self.assertEqual(update["accessTechnologyId"], 1)
        no_region = resource(4).model_copy(update={"region_id": "", "region": ""})
        sent = app.cst_payload_for_resource(no_region, "SEND", "tx-1", "c")
        self.assertEqual(sent["data"][0]["regionId"], app.CST_FALLBACK_REGION_ID, "regionId is mandatory: the default region fills a missing one")
        self.assertEqual(app.cst_data_quality_issues(no_region, "SEND", sent), [])

    def test_unassigned_fingerprint_ignores_old_organization(self):
        sent_before = {"data": [{"assignmentStatusId": 1, "organizationName": "Alpha"}]}
        self.assertEqual(app.cst_sync_fingerprint(sent_before), app.cst_sync_fingerprint({"data": [record(1, "UPDATE")]}))


if __name__ == "__main__":
    unittest.main()
