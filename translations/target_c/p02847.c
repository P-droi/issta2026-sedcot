#include<stdio.h>
int main(){
    int x;
    char b[4];
    scanf("%s",b);
    if(b[0]='S'&&b[1]=='U'&&b[2]=='N')x=7;
    else if(b[0]='M'&&b[1]=='O'&&b[2]=='N')x=6;
    else if(b[0]='T'&&b[1]=='U'&&b[2]=='E')x=5;
    else if(b[0]='W'&&b[1]=='E'&&b[2]=='D')x=4;
    else if(b[0]='T'&&b[1]=='H'&&b[2]=='U')x=3;
    else if(b[0]='F'&&b[1]=='R'&&b[2]=='I')x=2;
    else x=1;
    printf("%d\n",x);
    return 0;
    
}