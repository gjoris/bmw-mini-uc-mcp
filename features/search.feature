Feature: Search used BMW and MINI cars near a postcode
  As a buyer around Berlaar
  I want to list electric BMW Premium Selection and MINI Next cars within a radius
  So that I only see cars I can drive to

  Background:
    Given the stock contains the MINI Aceman E at Ottevaere Hever and a petrol BMW X1 in Turnhout

  Scenario: Electric cars within 50 km of 2590 Berlaar
    When I search for "elektrisch" cars within 50 km of postcode "2590"
    Then I get 1 car
    And the first car is a "MINI Aceman E" at "Ottevaere" about 17 km away
    And its detail URL opens on "https://www.mini.be/nl-be/sl/vehicle_finder#/details/"

  Scenario: A radius that is too small finds nothing
    When I search for "elektrisch" cars within 5 km of postcode "2590"
    Then I get 0 cars

  Scenario: Petrol cars are a separate fuel
    When I search for "benzine" cars without a location
    Then I get 1 car
    And the first car is a "X1 xDrive20i" from brand "BMW"

  Scenario: Young used MINIs that only the MINI finder lists are included
    Given the MINI finder also lists a young used MINI at BMW Belgium Luxembourg in Bornem
    When I search for "elektrisch" cars within 50 km of postcode "2590"
    Then I get 2 cars
    And one car comes from "mini.be" at "BMW Belgium Luxembourg NV/SA"
