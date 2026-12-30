*** Settings ***
Documentation     The same prompts for every build of the demo app. Build the APKs with build.sh, install one, then run
...               robot --outputdir results demo.robot
...               Builds a and b must pass. In the build "broken", the first two tests must fail with FAILED.
Library           AgentRobot
Test Setup        Open App    com.example.climatedemo

*** Test Cases ***
Raise The Temperature
    Agent Do    On the home screen, find the Climate app and open it.
    ...         Then tap the button that raises the driver temperature once.
    ...         The driver temperature must be higher than before.

Raise The Temperature With Exact Values
    Agent Click    the Climate app
    ${before} =    Agent Get    the driver temperature, only the number without the unit
    Agent Click    the button that raises the driver temperature
    ${after} =    Agent Get    the driver temperature, only the number without the unit
    Should Be Equal As Numbers    ${after}    ${${before} + 0.5}    FAILED: the temperature went from ${before} to ${after}

An Item That Is Not There
    [Documentation]    The agent must say so and not tap the closest other item.
    Run Keyword And Expect Error    BLOCKED:*    Agent Click    the seat massage button
