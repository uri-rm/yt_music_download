import { createNavigationContainerRef } from '@react-navigation/native';

export type RootParamList = {
  Tabs: undefined;
  GroupDetail: { groupId: string };
  Player: undefined;
};

export const navigationRef = createNavigationContainerRef<RootParamList>();
