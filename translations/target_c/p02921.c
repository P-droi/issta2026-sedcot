#include <stdio.h>

int main(){
    char s1[4],s2[4];
    int i,count=0;
	scanf("%s",s1);
    scanf("%s",s2);
    for(i=0;i<3;i++) if(s1[i] == s2[i]) count++;
    printf("%d\n",count);
}