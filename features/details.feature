Feature: Car details with equipment flags and warranty
  As a buyer
  I want the equipment of one car with flags for heat pump, tow hitch and 360° camera
  So that I can check the options I need without reading the whole list

  Scenario: The MINI Aceman E has a 360° camera through the Parking Assistant Pack Plus
    Given the stock contains the MINI Aceman E at Ottevaere Hever and a petrol BMW X1 in Turnhout
    When I open car "01913275-9961-79f6-b237-94b2f1296dab"
    Then flag "camera_360" is "yes" because of "Parking Assistant Pack Plus"
    And flag "heat_pump" is "not listed"
    And the warranty is 24 months of "MINI Used Car Next"

  Scenario: Only a tow-hitch preparation is not a tow hitch
    Given the stock contains a MINI with only the option "Trekhaakvoorbereiding"
    When I open car "00000000-0000-0000-0000-000000000099"
    Then flag "tow_hitch" is "prepared"
    And the braked towing capacity is 750 kg
