*** Settings ***
Documentation     Many buttons that look the same, without id, text or description. Needs a model that sees pictures,
...               because only the picture shows which icon is "edit" and which is "delete".
Library           AgentRobot
Test Setup        Open App    com.example.climatedemo/.ProfilesActivity

*** Test Cases ***
Delete By Name
    Agent Click    the delete button of Profile2
    Top Text Should Be    Deleted Profile2

Edit By Name
    Agent Click    the edit button of Profile4
    Top Text Should Be    Edit Profile4

Delete By Position
    Agent Click    the third delete button from the top
    Top Text Should Be    Deleted Profile3

Profile That Is Not There
    Run Keyword And Expect Error    BLOCKED:*    Agent Click    the delete button of Profile9

*** Keywords ***
Top Text Should Be
    [Documentation]    Without AI, so that the agent does not check itself.
    [Arguments]    ${expected}
    ${lib} =    Get Library Instance    AgentRobot
    ${screen} =    Call Method    ${lib.agent}    look
    Should Be Equal    ${screen.elements[0].text}    ${expected}
