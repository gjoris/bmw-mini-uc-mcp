Feature: The API key is refreshed from the vehicle-finder page
  The data service needs the key that bmw.be embeds in its page config.
  BMW can rotate that key at any time.

  Scenario: A rotated key is picked up automatically
    Given the stock contains the MINI Aceman E at Ottevaere Hever and a petrol BMW X1 in Turnhout
    And the server has already used the old key
    When BMW rotates the key on the page
    And I search for "elektrisch" cars without a location
    Then I get 1 car
    And the server uses the new key

  Scenario: The MINI page is used when the BMW page cannot be read
    Given the stock contains the MINI Aceman E at Ottevaere Hever and a petrol BMW X1 in Turnhout
    And the vehicle-finder page is down
    When I search for "elektrisch" cars without a location
    Then I get 1 car
    And the key source is "mini page"

  Scenario: The last known key is used when no page can be read
    Given the stock contains the MINI Aceman E at Ottevaere Hever and a petrol BMW X1 in Turnhout
    And the vehicle-finder page is down
    And the MINI vehicle-finder page is down
    When I search for "elektrisch" cars without a location
    Then I get 1 car
    And the key source is "fallback"
