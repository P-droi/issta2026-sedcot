#include<stdio.h>

int main()
{
    char s[4];
    scanf("%s",s);
    int R=0;
    for(int i=0; i<3; i++)
        if(s[i]=='R') R++; 
    if(R!=2) printf("%d\n",R);
    else if(s[1]=='R') printf("%d\n",2);
    else printf("1\n");
}