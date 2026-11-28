def test_segments_pagination_filter_sort(client, analyst_headers, fitted_analysis):
    url = f"/api/v1/analyses/{fitted_analysis}/segments"
    full = client.get(url, headers=analyst_headers).json()
    assert full["total"] == len(full["items"]) == 40 and full["limit"] is None
    assert sum(s["customers"] for s in full["summary"]["segments"]) == 40
    assert sum(lv["customers"] for lv in full["summary"]["levels"]) == 40

    page = client.get(url, headers=analyst_headers, params={"limit": 5, "offset": 5}).json()
    assert [i["customer_id"] for i in page["items"]] == [i["customer_id"] for i in full["items"][5:10]]

    top = client.get(url, headers=analyst_headers, params={"sort": "-loyalty_score", "limit": 10}).json()
    scores = [i["loyalty_score"] for i in top["items"]]
    assert scores == sorted(scores, reverse=True) and scores[0] == max(i["loyalty_score"] for i in full["items"])

    name = full["names"][0]
    only = client.get(url, headers=analyst_headers, params={"segment": name}).json()
    assert only["items"] and all(i["segment"] == name for i in only["items"])
    assert only["total"] == next(s["customers"] for s in full["summary"]["segments"] if s["name"] == name)

    found = client.get(url, headers=analyst_headers, params={"search": "1700"}).json()
    assert all("1700" in i["customer_id"] for i in found["items"]) and found["total"] == 10

    assert client.get(url, headers=analyst_headers, params={"sort": "nama"}).status_code == 422